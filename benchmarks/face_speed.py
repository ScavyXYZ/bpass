"""Time fresh observations at the configured lane cadence without hardware or database writes."""
import asyncio
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
# ruff: noqa: E402
from app.core.config import Config
from app.verification.turnstile import Turnstile
from app.vision.engine import VisionEngine

DATA = ROOT / "artifacts/eval"


async def measure(engine, images, cameras=1, fps=8):
    durations = []
    intervals = []

    async def lane(index):
        starts = []
        gate = Turnstile(None, gallery=object())
        gate.phase = index / cameras
        gate.worker = SimpleNamespace(config={"inference_fps": fps})

        async def tick():
            image = images[(len(starts) + index) % len(images)]
            started = time.perf_counter()
            starts.append(started)
            try:
                obs = await asyncio.to_thread(engine.observe, image)
                if obs.state == "ERROR":
                    raise RuntimeError(obs.reason)
                durations.append(1000 * (time.perf_counter() - started))
            except Exception as exc:
                raise asyncio.CancelledError from exc
            if len(starts) == len(images):
                raise asyncio.CancelledError

        gate.tick = tick
        try:
            await gate.run()
        except asyncio.CancelledError as exc:
            if exc.__cause__ or len(starts) != len(images):
                raise
        if len(starts) != len(images):
            raise RuntimeError("Incomplete timing run")
        intervals.extend(np.diff(starts) * 1000)

    await asyncio.gather(*(lane(i) for i in range(cameras)))
    return dict(cameras=cameras, fps_limit=fps, samples=len(durations),
                observation_median_ms=round(float(np.median(durations)), 2),
                interval_mean_ms=round(float(np.mean(intervals)), 2),
                fps_per_camera=round(1000 / float(np.mean(intervals)), 2))


def frames():
    images = []
    for i in range(26):
        image = cv2.imread(str(DATA / "paired/live_selfie" / f"{i}.jpg"))
        if image is None:
            raise ValueError("Run fetch_face_trials.py first")
        h, w = image.shape[:2]
        scale = min(1280 / w, 720 / h)
        resized = cv2.resize(image, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        y, x = (720 - resized.shape[0]) // 2, (1280 - resized.shape[1]) // 2
        frame[y:y + resized.shape[0], x:x + resized.shape[1]] = resized
        images.append(frame)
    return images


if __name__ == "__main__":
    engine = VisionEngine(Config(_env_file=None, mode="production", device="cuda"))
    if not engine.ready or not engine.liveness.status()["available"]:
        raise RuntimeError("Recognition models unavailable")
    images = frames()
    engine.observe(images[0])
    print(json.dumps([asyncio.run(measure(engine, images, n)) for n in (1, 4)], indent=2))
