import asyncio
import logging
import time

from app.verification.manager import VerificationManager

logger = logging.getLogger(__name__)


class InferenceScheduler:
    """Fair cyclic service, one shared model, no task/frame backlog. Priority adjusts cadence."""

    def __init__(self, verification: VerificationManager):
        self.verification = verification
        self.running = True
        self.cursor = 0
        self.errors = 0

    async def run(self) -> None:
        while self.running:
            keys = list(self.verification.active)
            if keys:
                offset = self.cursor % len(keys)
                keys = keys[offset:] + keys[:offset]
                self.cursor += 1
            for key in keys:
                session = self.verification.active.get(key)
                if not session:
                    continue
                worker = self.verification.cameras.workers.get(key)
                if not worker or worker.status != "ONLINE":
                    await self.verification.cancel_camera(key, "Camera unavailable")
                    continue
                if time.monotonic() - session.started > (45 if session.kind == "enroll" else 15):
                    await self.verification.finish(
                        session, False, "Verification timed out", "VERIFICATION_FAILED"
                    )
                    continue
                frame = worker.buffer.latest()
                cadence = worker.config["inference_fps"] * (0.8 + worker.config["priority"] * 0.2)
                if (
                    frame is None
                    or frame.sequence == worker.last_inference_sequence
                    or time.monotonic() - worker.last_inference_at < 1 / cadence
                ):
                    continue
                worker.inference_skipped += (
                    max(0, frame.sequence - worker.last_inference_sequence - 1)
                    if worker.last_inference_sequence
                    else 0
                )
                worker.last_inference_sequence = frame.sequence
                worker.last_inference_at = time.monotonic()
                start = time.monotonic()
                try:
                    if self.verification.config.mode == "demo":
                        observation = self.verification.demo_observation(session)
                    else:
                        observation = await asyncio.to_thread(self.verification.engine.observe, frame.image)
                    worker.latency_ms = (time.monotonic() - start) * 1000
                    worker.inference_times.append(time.monotonic())
                    if self.verification.config.mode == "production" and (
                        frame.timestamp < session.started or time.monotonic() - frame.timestamp > 0.75
                    ):
                        session.motion.reset()
                        session.passive.reset()
                        session.live_matches = 0
                        session.samples.clear()
                        continue
                    await self.verification.process(
                        session, observation, frame.image, captured_at=frame.timestamp
                    )
                except Exception:
                    self.errors += 1
                    logger.exception("inference_session_failed")
                    await self.verification.finish(session, False, "Inference failed", "ERROR")
            await asyncio.sleep(0.01)
