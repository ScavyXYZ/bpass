"""Hands-free identification for one explicitly configured pilot lane."""

import asyncio
import logging
import time

from app.database.store import utcnow
from app.verification.gallery import Gallery
from app.vision.passive import PassivePresence

logger = logging.getLogger(__name__)


def resolve_lanes(store, cameras):
    lanes = []
    used = set()
    for name in cameras:
        rows = store.all(
            """SELECT c.id,c.access_point_id FROM cameras c
               JOIN hardware_devices h ON h.access_point_id=c.access_point_id
               JOIN access_points a ON a.id=c.access_point_id
               WHERE (c.id=? OR c.name=?) AND c.enabled=1 AND a.enabled=1 AND a.deleted_at IS NULL
               AND c.source_type IN ('usb','rtsp','http') AND h.kind='mock'""",
            (name, name),
        )
        if len(rows) != 1 or rows[0]["access_point_id"] in used:
            raise ValueError(
                "Each lane needs one unique enabled USB/RTSP/HTTP camera and distinct mock point"
            )
        used.add(rows[0]["access_point_id"])
        lanes.append((rows[0]["id"], rows[0]["access_point_id"]))
    if not lanes:
        raise ValueError("Select at least one camera")
    return lanes


class Turnstile:
    def __init__(self, manager, camera="webcam-local", point="webcam-door", gallery=None):
        self.gallery = gallery or Gallery(manager)
        self.manager = manager
        self.camera, self.point = camera, point
        self.worker = None
        self.phase = 0.0
        self.sequence = 0
        self.latched = False
        self.rejection_shown = False
        self.empty_since = None
        self.last_frame = 0.0
        self.display = "TURNSTILE_PAUSED"
        self.display_at = self.decision_at = 0.0
        self.box = None
        self.reset()

    def reset(self):
        self.passive = PassivePresence(classic=bool(self.manager and self.manager.config.classic_checks))
        self.candidate = None
        self.count = 0
        self.empty_since = None

    def eligible(self, worker):
        m = self.manager
        return (
            m.config.mode == "production"
            and (m.config.prototype or bool(m.config.turnstile_users))
            and worker is not None
            and worker.status == "ONLINE"
            and worker.config["source_type"] in ("usb", "rtsp", "http")
            and worker.config["access_point_id"] == self.point
            and self.camera not in m.active
            and m.hardware.snapshot(self.point).get("kind") == "mock"
        )

    async def tick(self):
        m = self.manager
        worker = m.cameras.workers.get(self.camera)
        if worker is not self.worker:
            self.worker, self.sequence = worker, 0
            self.reset()
        if not self.eligible(worker):
            self.display = "TURNSTILE_PAUSED"
            self.reset()
            if worker and self.camera not in m.active:
                worker.verification_state = "TURNSTILE_PAUSED"
            return
        frame = worker.buffer.latest()
        if not frame or frame.sequence <= self.sequence:
            return
        self.sequence = frame.sequence
        if time.monotonic() - frame.timestamp > 0.75:
            self.reset()
            return
        observation = await asyncio.to_thread(m.engine.observe, frame.image)
        if (
            m.cameras.workers.get(self.camera) is not worker
            or not self.eligible(worker)
            or time.monotonic() - frame.timestamp > 0.75
        ):
            self.reset()
            return
        if frame.timestamp - self.last_frame > 0.75:
            self.reset()
        self.last_frame = frame.timestamp
        await self.process(worker, observation, frame.timestamp, frame.image)
        self.box = observation.box
        self.display_at = frame.timestamp
        if not self.latched:
            self.display = worker.verification_state
            if observation.reason == "Exactly one face must be visible":
                self.display = "MULTIPLE"
        elif time.monotonic() - self.decision_at > 2:
            self.display = "CLEAR"

    def show_rejection(self, worker):
        # Continuous recognition produces many observations for one visitor.
        if not self.rejection_shown:
            worker.last_denial_at = time.monotonic()
            self.manager.board_alerts.appendleft(dict(
                created_at=utcnow(), camera_id=self.camera, point=self.point, result=worker.verification_state
            ))
            self.rejection_shown = True

    async def process(self, worker, obs, timestamp, image=None):
        if obs.state == "WAITING_FOR_IDENTIFIER":
            self.rejection_shown = False
        m = self.manager
        if self.latched:
            if obs.state != "WAITING_FOR_IDENTIFIER":
                self.empty_since = None
            elif self.empty_since is None:
                self.empty_since = timestamp
            elif timestamp - self.empty_since >= 1 and m.hardware.snapshot(self.point)["state"] == "LOCKED":
                self.latched = False
                self.reset()
                worker.verification_state = "TURNSTILE_READY"
            return
        if obs.state != "VERIFYING" or obs.embedding is None or obs.liveness != "LIVE":
            self.reset()
            worker.verification_state = (
                "TURNSTILE_READY"
                if obs.state == "WAITING_FOR_IDENTIFIER"
                else "LIVENESS_FAILED"
                if obs.liveness == "SPOOF"
                else "CHECKING_QUALITY"
                if obs.state != "ERROR"
                else "ERROR"
            )
            if worker.verification_state == "LIVENESS_FAILED":
                self.show_rejection(worker)
            return
        if (
            not await self.gallery.refresh()
            or not self.eligible(worker)
            or m.cameras.workers.get(self.camera) is not worker
            or time.monotonic() - timestamp > 0.75
        ):
            self.reset()
            return
        candidate = self.gallery.match(obs.embedding)
        if candidate is None:
            self.reset()
            worker.verification_state = "NOT_RECOGNIZED"
            self.show_rejection(worker)
            return
        if candidate != self.candidate:
            self.reset()
            self.candidate = candidate
        self.count = self.passive.push(obs, timestamp)
        worker.verification_state = "VERIFYING" if self.count else "CHECKING_QUALITY"
        if not self.passive.confirmed(m.config.passive_frames):
            return
        if not self.eligible(worker) or m.hardware.snapshot(self.point)["state"] != "LOCKED":
            self.reset()
            return
        self.latched = True
        m.create({"id": candidate[0]}, self.camera)
        session = m.active[self.camera]
        session.passive = self.passive
        self.reset()
        try:
            await m.process(session, obs, image, captured_at=timestamp)
            self.decision_at = time.monotonic()
            self.display = worker.verification_state
        finally:
            if m.active.get(self.camera) is session:
                await m.cancel_camera(self.camera, "Automatic check interrupted")

    async def run(self):
        deadline = time.monotonic()
        previous = None
        while True:
            try:
                await self.tick()
            except Exception:
                self.display = "ERROR"
                self.reset()
                if self.worker:
                    self.worker.verification_state = "ERROR"
                logger.exception("turnstile_check_failed")
                await asyncio.sleep(1)
            # Count inference and shared-engine queue time toward the frame interval.
            interval = 1 / max(1, self.worker.config["inference_fps"]) if self.worker else 0.25
            # Stagger lanes sharing the detector. Skip missed slots instead of
            # queueing stale frames, and avoid accumulating timer rounding errors.
            now = time.monotonic()
            if previous != (interval, self.phase):
                deadline = now - now % interval + self.phase * interval
                previous = (interval, self.phase)
                if deadline <= now:
                    deadline += interval
            else:
                deadline += interval
                if deadline < now:
                    deadline = now
            await asyncio.sleep(max(0, deadline - now))
