import time
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

from app.access.controller import AccessController
from app.cameras.manager import CameraManager
from app.core.config import Config
from app.core.security import Vault, password_matches
from app.database.store import Store, uid, utcnow
from app.events.bus import EventBus
from app.hardware.controller import HardwareController
from app.vision.motion import HeadTurn
from app.vision.passive import PassivePresence
from app.vision.engine import Observation, VisionEngine


@dataclass
class ActiveSession:
    id: str
    user_id: str
    camera_id: str
    point_id: str | None
    kind: str
    demo_result: str = "match"
    started: float = field(default_factory=time.monotonic)
    samples: list[np.ndarray] = field(default_factory=list)
    last_sample_at: float = 0
    live_matches: int = 0
    passive: PassivePresence = field(default_factory=lambda: PassivePresence(strict=True))
    motion: HeadTurn = field(default_factory=HeadTurn)
    hands_free: bool = False
    photo: bytes | None = None


class VerificationManager:
    def __init__(
        self,
        config: Config,
        store: Store,
        cameras: CameraManager,
        engine: VisionEngine,
        vault: Vault,
        access: AccessController,
        hardware: HardwareController,
        bus: EventBus,
    ):
        self.config, self.store, self.cameras = config, store, cameras
        self.engine, self.vault, self.access = engine, vault, access
        self.hardware, self.bus = hardware, bus
        self.active: dict[str, ActiveSession] = {}
        self.board_alerts = deque(maxlen=12)
        self.creation_lock = threading.RLock()
        self.last_e2e_ms = 0.0

    def consent(self, user_id: str) -> bool:
        return (
            self.store.one(
                "SELECT id FROM consent_records WHERE user_id=? AND revoked_at IS NULL", (user_id,)
            )
            is not None
        )

    def create(self, user: dict, camera_id: str, kind: str = "verify", demo_result: str = "match") -> dict:
        with self.creation_lock:
            return self._create(user, camera_id, kind, demo_result)

    def _create(self, user: dict, camera_id: str, kind: str, demo_result: str) -> dict:
        if camera_id in self.active:
            raise ValueError("Camera already has an active session")
        worker = self.cameras.workers.get(camera_id)
        if not worker or worker.status != "ONLINE":
            raise ValueError("Camera is not online")
        point = worker.config["access_point_id"]
        if not point and not (kind == "enroll" and worker.config.get("checkout")):
            raise ValueError("Assign camera to an access point first")
        if not self.consent(user["id"]):
            raise ValueError("Active biometric consent required")
        if kind == "verify" and not self.store.one(
            "SELECT user_id FROM biometric_templates WHERE user_id=?", (user["id"],)
        ):
            raise ValueError("User has no biometric template")
        if self.config.mode == "production" and worker.config["source_type"] == "synthetic":
            raise ValueError("Synthetic sources cannot provide production biometrics")
        if self.config.mode == "production" and not self.engine.ready:
            raise ValueError(self.engine.error or "Real face models are not loaded")
        session = ActiveSession(uid(), user["id"], camera_id, point, kind, demo_result)
        session.passive = PassivePresence(strict=True, classic=self.config.classic_checks)
        self.store.insert(
            "verification_sessions",
            dict(
                id=session.id,
                user_id=user["id"],
                camera_id=camera_id,
                access_point_id=point,
                state="WAITING_FOR_IDENTIFIER",
                reason=f"{kind} started",
                created_at=utcnow(),
                simulated=int(self.config.mode == "demo"),
            ),
        )
        self.active[camera_id] = session
        worker.verification_state = "WAITING_FOR_IDENTIFIER"
        return self.get(session.id)

    def get(self, session_id: str) -> dict[str, Any]:
        value = self.store.one("SELECT * FROM verification_sessions WHERE id=?", (session_id,))
        if not value:
            raise KeyError("Session not found")
        active = self.active.get(value["camera_id"])
        if active and active.id == session_id and active.kind == "enroll":
            value["samples"] = len(active.samples)
        return value

    def transition(self, session: ActiveSession, state: str, reason: str) -> None:
        worker = self.cameras.workers.get(session.camera_id)
        if worker:
            worker.verification_state = state
        self.store.execute(
            "UPDATE verification_sessions SET state=?,reason=? WHERE id=?", (state, reason, session.id)
        )
        self.bus.publish(
            "verification",
            dict(
                id=session.id,
                camera_id=session.camera_id,
                state=state,
                reason=reason,
                simulated=self.config.mode == "demo",
            ),
        )

    async def finish(
        self,
        session: ActiveSession,
        verified: bool,
        reason: str,
        state: str | None = None,
        method: str = "face",
    ) -> None:
        # Recheck live permissions/consent after inference and before commanding the actuator.
        if method == "face" and not self.consent(session.user_id):
            verified, reason, state = False, "Consent revoked", "VERIFICATION_FAILED"
        granted, policy_reason = self.access.decide(session.user_id, session.point_id, verified)
        if granted:
            point = self.store.one("SELECT * FROM access_points WHERE id=?", (session.point_id,))
            try:
                await self.hardware.unlock(session.point_id, point["unlock_seconds"], session.id)
            except Exception:
                granted, reason, state = False, "Actuator unavailable or ACK invalid", "ERROR"
        reason = policy_reason if verified and state != "ERROR" else reason
        terminal = "ACCESS_GRANTED" if granted else (state or "ACCESS_DENIED")
        self.transition(session, terminal, reason)
        self.last_e2e_ms = (time.monotonic() - session.started) * 1000
        self.store.execute(
            "UPDATE verification_sessions SET finished_at=?,latency_ms=? WHERE id=?",
            (utcnow(), self.last_e2e_ms, session.id),
        )
        event = dict(
            id=uid(),
            user_id=session.user_id,
            camera_id=session.camera_id,
            access_point_id=session.point_id,
            session_id=session.id,
            result=terminal,
            reason=reason,
            method=method,
            created_at=utcnow(),
            simulated=int(
                self.config.mode == "demo" or self.hardware.snapshot(session.point_id).get("simulated", False)
            ),
        )
        with self.store.transaction() as db:
            db.execute(
                "INSERT INTO access_events ("
                + ",".join(event)
                + ") VALUES ("
                + ",".join("?" for _ in event)
                + ")",
                tuple(event.values()),
            )
            if granted and session.photo:
                # Infer across all terminals inside the same transaction as the new passage.
                previous = db.execute(
                    """SELECT p.direction FROM access_events e JOIN passages p ON p.event_id=e.id
                       WHERE e.user_id=? ORDER BY e.created_at DESC,e.rowid DESC LIMIT 1""",
                    (session.user_id,),
                ).fetchone()
                direction = "out" if previous and previous[0] == "in" else "in"
                db.execute(
                    """INSERT INTO passages SELECT ?,?,p.name,c.name,?
                       FROM access_points p JOIN cameras c ON c.id=? WHERE p.id=?""",
                    (event["id"], direction, session.photo, session.camera_id, session.point_id),
                )
        self.bus.publish("access_event", event)
        self.active.pop(session.camera_id, None)
        worker = self.cameras.workers.get(session.camera_id)
        if worker:
            worker.overlay = None
            if granted:
                worker.last_denial_at = None
            elif session.kind != "enroll" and terminal in {"ACCESS_DENIED", "LIVENESS_FAILED"}:
                worker.last_denial_at = time.monotonic()

    async def cancel_camera(self, camera_id: str, reason: str) -> None:
        session = self.active.get(camera_id)
        if session:
            await self.finish(session, False, reason, "VERIFICATION_FAILED")

    async def process(
        self, session: ActiveSession, observation: Observation, image=None, *, captured_at: float | None = None
    ) -> None:
        if self.active.get(session.camera_id) is not session:
            return
        worker = self.cameras.workers.get(session.camera_id)
        if worker:
            worker.overlay = observation.box
        self.transition(session, observation.state, observation.reason)
        if observation.state == "ERROR":
            await self.finish(session, False, observation.reason, "ERROR")
            return
        if observation.embedding is None or observation.state != "VERIFYING":
            session.passive.reset()
            session.motion.reset()
            if not self.config.classic_checks:
                session.samples.clear()
            session.live_matches = 0
            self.store.execute(
                "UPDATE verification_sessions SET consecutive_live=0,face_match=NULL,similarity=NULL,liveness='UNKNOWN',liveness_score=NULL,liveness_reason=? WHERE id=?",
                (observation.reason, session.id),
            )
            return
        self.store.execute(
            "UPDATE verification_sessions SET liveness=?,quality=?,detection_confidence=?,model_id=?,liveness_score=?,liveness_reason=?,liveness_model=? WHERE id=?",
            (
                observation.liveness,
                observation.quality,
                observation.detection_confidence,
                "demo-synthetic-v1" if self.config.mode == "demo" else self.engine.model_id,
                observation.liveness_score,
                observation.liveness_reason,
                observation.liveness_model,
                session.id,
            ),
        )
        if not self.consent(session.user_id):
            await self.finish(session, False, "Consent revoked", "VERIFICATION_FAILED")
            return
        if session.kind == "enroll":
            if self.config.classic_checks and observation.liveness == "SPOOF":
                await self.finish(session, False, "Liveness failed", "LIVENESS_FAILED")
                return
            real = self.config.mode == "production" and not self.config.classic_checks
            if real and observation.liveness != "LIVE":
                session.samples.clear()
                session.motion.reset()
                if observation.liveness == "SPOOF":
                    await self.finish(session, False, "Liveness failed", "LIVENESS_FAILED")
                else:
                    self.transition(session, "CHECKING_QUALITY", "Liveness uncertain")
                return
            now = time.monotonic()
            if real:
                if now - session.motion.last > 0.75 or now - session.motion.started > 8:
                    session.motion.reset()
                    session.samples.clear()
                if now - session.last_sample_at < 0.3:
                    self.transition(session, "CHECKING_QUALITY", session.motion.prompt)
                    return
                complete = session.motion.check(observation, now)
                if session.motion.baseline is None:
                    session.samples.clear()
                stage = 3 if complete else 2 if session.motion.turned else int(session.motion.baseline is not None)
                if stage != len(session.samples) + 1:
                    self.transition(session, "CHECKING_QUALITY", session.motion.prompt)
                    return
            elif now - session.last_sample_at < 0.3:
                return
            if session.samples and self.engine.similarity(session.samples[0], observation.embedding) < 0.7:
                await self.finish(session, False, "Inconsistent enrollment samples", "VERIFICATION_FAILED")
                return
            session.samples.append(observation.embedding)
            session.last_sample_at = time.monotonic()
            self.transition(session, "CHECKING_QUALITY",
                            session.motion.prompt if real else f"Accepted sample {len(session.samples)}/3")
            if len(session.samples) < 3:
                return
            average = np.mean(session.samples, axis=0).astype(np.float32)
            average /= max(float(np.linalg.norm(average)), 1e-8)
            encrypted = self.vault.encrypt(average.tobytes())
            model = "demo-synthetic-v1" if self.config.mode == "demo" else self.engine.model_id
            self.store.execute(
                "INSERT INTO biometric_templates VALUES (?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET encrypted=excluded.encrypted,model=excluded.model,created_at=excluded.created_at",
                (session.user_id, encrypted, model, utcnow()),
            )
            if session.hands_free:
                self.store.execute("UPDATE users SET hands_free=1 WHERE id=?", (session.user_id,))
            self.transition(session, "STANDBY", "Enrollment complete; no door command issued")
            self.store.execute(
                "UPDATE verification_sessions SET finished_at=? WHERE id=?", (utcnow(), session.id)
            )
            self.store.audit("enrollment", "Biometric template enrolled", session.user_id)
            self.active.pop(session.camera_id, None)
            if worker:
                worker.overlay = None
            return
        stored = self.store.one("SELECT * FROM biometric_templates WHERE user_id=?", (session.user_id,))
        expected_model = "demo-synthetic-v1" if self.config.mode == "demo" else self.engine.model_id
        if not expected_model or not stored or stored["model"] != expected_model:
            await self.finish(session, False, "Template missing or incompatible", "VERIFICATION_FAILED")
            return
        try:
            template = np.frombuffer(self.vault.decrypt(stored["encrypted"]), dtype=np.float32)
            score = self.engine.similarity(template, observation.embedding)
            match = score >= self.config.similarity_threshold
            self.store.execute(
                "UPDATE verification_sessions SET face_match=?,similarity=? WHERE id=?",
                (int(match), score, session.id),
            )
        except Exception:
            await self.finish(session, False, "Template decryption or comparison failed", "ERROR")
            return
        if observation.liveness != "LIVE":
            session.passive.reset()
            session.live_matches = 0
            self.store.execute(
                "UPDATE verification_sessions SET consecutive_live=0 WHERE id=?", (session.id,)
            )
            if self.config.mode == "production" and observation.liveness == "UNKNOWN":
                self.transition(
                    session,
                    "VERIFYING",
                    "Face matched; waiting for confident live presence. " + observation.liveness_reason
                    if match
                    else "Face mismatch; waiting for live presence",
                )
                return
            await self.finish(
                session,
                False,
                "Liveness failed"
                if observation.liveness == "SPOOF"
                else "Face matched, but liveness uncertain; use PIN or supervised access"
                if match
                else "Face mismatch; liveness uncertain",
                "LIVENESS_FAILED" if observation.liveness == "SPOOF" else "VERIFICATION_FAILED",
            )
            return
        if not match:
            session.live_matches = 0
            self.store.execute(
                "UPDATE verification_sessions SET consecutive_live=0 WHERE id=?", (session.id,)
            )
            await self.finish(session, False, "Face mismatch")
            return
        session.live_matches = (
            1 if self.config.mode == "demo" else session.passive.push(observation, captured_at)
        )
        self.store.execute(
            "UPDATE verification_sessions SET consecutive_live=? WHERE id=?",
            (session.live_matches, session.id),
        )
        required = 1 if self.config.mode == "demo" else self.config.passive_frames
        if self.config.mode == "production" and not session.passive.confirmed(required):
            self.transition(
                session,
                "VERIFYING",
                f"Face matched; checking live presence ({session.live_matches} frames)",
            )
            return
        if image is not None:
            crop = image
            if observation.box:
                x, y, w, h = observation.box
                crop = image[max(0, y - h // 3) : y + h + h // 3, max(0, x - w // 3) : x + w + w // 3]
            if not crop.size:
                crop = image
            scale = min(1, 480 / max(crop.shape[:2]))
            if scale < 1:
                crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            ok, jpeg = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if not ok:
                raise ValueError("Cannot encode passage photo")
            session.photo = self.vault.encrypt(jpeg.tobytes())
        await self.finish(session, match, "Face mismatch" if not match else "Identity verified")

    async def pin(self, user: dict, camera_id: str, value: str | None) -> dict:
        worker = self.cameras.workers.get(camera_id)
        if not worker or not worker.config["access_point_id"]:
            raise ValueError("Camera or assigned access point missing")
        if camera_id in self.active:
            raise ValueError("Camera has an active session")
        session = ActiveSession(uid(), user["id"], camera_id, worker.config["access_point_id"], "pin")
        self.store.insert(
            "verification_sessions",
            dict(
                id=session.id,
                user_id=user["id"],
                camera_id=camera_id,
                access_point_id=session.point_id,
                state="VERIFYING",
                created_at=utcnow(),
                simulated=int(self.config.mode == "demo"),
            ),
        )
        ok = bool(value and user["pin_hash"] and password_matches(value, user["pin_hash"]))
        await self.finish(session, ok, "PIN verified" if ok else "PIN invalid", method="pin")
        return self.get(session.id)

    @staticmethod
    def demo_observation(session: ActiveSession) -> Observation:
        # Deterministic test vector from an explicitly claimed fictional identity.
        import hashlib

        raw = hashlib.sha256(session.user_id.encode()).digest()
        vector = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 127
        vector /= np.linalg.norm(vector)
        if session.demo_result == "mismatch":
            vector = -vector
        live = {"spoof": "SPOOF", "uncertain": "UNKNOWN"}.get(session.demo_result, "LIVE")
        return Observation(
            "VERIFYING", "SIMULATED observation; no face inference", vector, [540, 260, 180, 220], 100, live
        )
