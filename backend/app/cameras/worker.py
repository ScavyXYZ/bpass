import logging
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

import cv2

from app.cameras.buffer import LatestFrameBuffer
from app.cameras.droidcam import DroidCamCapture, open_droidcam
from app.cameras.sources import synthetic_frame

logger = logging.getLogger(__name__)


class CameraWorker:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.buffer = LatestFrameBuffer()
        self.status = "CONNECTING" if config["enabled"] else "DISABLED"
        self.error: str | None = None
        self.stop_signal = threading.Event()
        self.forced_offline = threading.Event()
        self.thread: threading.Thread | None = None
        self.started = time.monotonic()
        self.timestamps: deque[float] = deque(maxlen=120)
        self.inference_times: deque[float] = deque(maxlen=120)
        self.latency_ms = 0.0
        self.inference_skipped = 0
        self.errors = 0
        self.total_frames = 0
        self.last_inference_sequence = 0
        self.last_inference_at = 0.0
        self.overlay: list[int] | None = None
        self.verification_state = "STANDBY"
        self.last_denial_at: float | None = None
        self._jpeg: tuple[int, bytes] = (0, b"")
        self._jpeg_lock = threading.Lock()

    def start(self) -> None:
        if self.config["enabled"]:
            self.thread = threading.Thread(target=self._run, name=f"capture-{self.config['id']}", daemon=True)
            self.thread.start()

    def stop(self) -> None:
        self.stop_signal.set()
        if self.thread:
            self.thread.join(timeout=6)
        self.buffer.clear()
        self.status = "DISABLED"

    def _open(self) -> cv2.VideoCapture | DroidCamCapture:
        kind, source = self.config["source_type"], self.config["source"]
        if kind in ("usb", "virtual"):
            if sys.platform == "win32":
                bridge = open_droidcam(int(source), self.config["width"], self.config["height"])
                if bridge is not None:
                    return bridge
            # DirectShow supports the Iriun virtual camera tested on Windows.
            capture = cv2.VideoCapture(int(source), cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
            if not capture.isOpened() and sys.platform == "win32":
                capture.release()
                capture = cv2.VideoCapture(int(source), cv2.CAP_MSMF)
        elif kind in ("rtsp", "http"):
            capture = cv2.VideoCapture(
                source,
                cv2.CAP_FFMPEG,
                [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 3000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 3000],
            )
        else:
            if not Path(source).is_file():
                raise RuntimeError("Video file does not exist")
            capture = cv2.VideoCapture(source)
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.config["width"])
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config["height"])
        capture.set(cv2.CAP_PROP_FPS, self.config["capture_fps"])
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return capture

    def _run(self) -> None:
        capture: cv2.VideoCapture | DroidCamCapture | None = None
        sequence = 0
        deadline = time.monotonic()
        try:
            while not self.stop_signal.is_set():
                if self.forced_offline.is_set():
                    self.status = "OFFLINE"
                    self.buffer.clear()
                    self.stop_signal.wait(0.1)
                    continue
                try:
                    if self.config["source_type"] == "synthetic":
                        try:
                            seed = int(self.config["source"])
                        except ValueError:
                            seed = 1
                        image = synthetic_frame(self.config["width"], self.config["height"], seed, sequence)
                    else:
                        if capture is None:
                            self.status = "CONNECTING" if self.errors == 0 else "RECONNECTING"
                            capture = self._open()
                        if not capture.isOpened():
                            raise RuntimeError("Cannot open source; check device/path/network")
                        ok, image = capture.read()
                        if not ok and self.config["source_type"] == "file":
                            capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                            ok, image = capture.read()
                        if not ok:
                            raise RuntimeError("Source returned no frame")
                        if image.shape[:2] != (self.config["height"], self.config["width"]):
                            image = cv2.resize(image, (self.config["width"], self.config["height"]))
                    if self.status != "ONLINE":
                        logger.info("camera_online", extra={"camera_id": self.config["id"]})
                    self.buffer.publish(image)
                    self.total_frames += 1
                    self.timestamps.append(time.monotonic())
                    sequence += 1
                    self.status, self.error = "ONLINE", None
                except Exception:
                    self.status, self.error = "ERROR", "Source unavailable; reconnect scheduled"
                    self.errors += 1
                    self.buffer.clear()
                    logger.warning("camera_capture_failed", extra={"camera_id": self.config["id"]})
                    if capture is not None:
                        capture.release()
                        capture = None
                    self.stop_signal.wait(self.config["reconnect_timeout"])
                    continue
                # Absolute cadence avoids accumulating Windows wait-timer rounding on every frame.
                deadline = max(deadline + 1 / self.config["capture_fps"], time.monotonic())
                self.stop_signal.wait(max(0, deadline - time.monotonic()))
        finally:
            if capture is not None:
                capture.release()

    def jpeg(self) -> bytes | None:
        frame = self.buffer.latest()
        if frame is None or self.status != "ONLINE":
            return None
        # Encode once per new frame, shared by viewers. Never mutate the raw inference input.
        with self._jpeg_lock:
            if self._jpeg[0] != frame.sequence:
                image = frame.image
                if self.overlay:
                    image = image.copy()
                    x, y, w, h = self.overlay
                    cv2.rectangle(image, (x, y), (x + w, y + h), (92, 200, 168), 2)
                ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 75])
                if not ok:
                    return None
                self._jpeg = (frame.sequence, data.tobytes())
            return self._jpeg[1]

    @staticmethod
    def fps(times: deque[float]) -> float:
        recent = [t for t in list(times) if time.monotonic() - t < 3]
        return round((len(recent) - 1) / (recent[-1] - recent[0]), 1) if len(recent) > 1 else 0.0

    def snapshot(self) -> dict[str, Any]:
        return dict(
            status=self.status,
            error=self.error,
            capture_fps_actual=self.fps(self.timestamps),
            inference_fps_actual=self.fps(self.inference_times),
            inference_latency_ms=round(self.latency_ms, 2),
            queue_size=int(self.buffer.latest() is not None),
            replaced_frames=self.buffer.replaced,
            dropped_frames=self.inference_skipped,
            uptime_seconds=round(time.monotonic() - self.started),
            errors=self.errors,
            total_frames=self.total_frames,
            error_rate=round(self.errors / max(1, self.total_frames + self.errors), 6),
            verification_state=self.verification_state,
            bounding_box=self.overlay,
        )
