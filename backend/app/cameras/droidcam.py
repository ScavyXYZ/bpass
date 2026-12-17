"""Windows DroidCam driver bridge for OpenCV builds unable to open its DirectShow pin."""

import shutil
import subprocess
import threading
from queue import Empty, Full, Queue

import cv2
import numpy as np


def open_droidcam(index: int, width: int, height: int):
    from cv2_enumerate_cameras import enumerate_cameras

    try:
        devices = list(enumerate_cameras(cv2.CAP_DSHOW))
    except (OSError, RuntimeError, cv2.error):
        return None
    device = next((d for d in devices if d.index == index), None)
    if not device or device.name != "DroidCam Video":
        return None
    if sum(d.name == device.name for d in devices) != 1:
        raise RuntimeError("Ambiguous DroidCam device")
    executable = shutil.which("ffmpeg")
    if not executable:
        return None
    return DroidCamCapture(executable, width, height)


class DroidCamCapture:
    def __init__(self, executable, width, height):
        self.shape = (height, width, 3)
        self.size = width * height * 3
        self.frames = Queue(maxsize=1)
        self.process = subprocess.Popen(
            [
                executable, "-nostdin", "-loglevel", "error", "-f", "dshow",
                "-i", "video=DroidCam Video", "-an", "-vf", f"scale={width}:{height}",
                "-fps_mode", "passthrough", "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1",
            ],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.reader = threading.Thread(target=self._pump, name="droidcam-video", daemon=True)
        self.reader.start()

    def _pump(self):
        # Drain the pipe at source speed and discard superseded frames.
        with self.process.stdout as stream:
            while True:
                data = stream.read(self.size)
                if len(data) != self.size:
                    return
                # All-zero YUY2 from the inactive driver converts to flat green.
                # Discard it before it can reach preview or face verification.
                if data[0] == data[2] == 0 and 133 <= data[1] <= 137 and data == data[:3] * (self.size // 3):
                    continue
                try:
                    self.frames.put_nowait(data)
                except Full:
                    try:
                        self.frames.get_nowait()
                    except Empty:
                        pass
                    self.frames.put_nowait(data)

    def isOpened(self):
        return self.process.poll() is None

    def read(self):
        try:
            raw = self.frames.get(timeout=3)
        except Empty:
            return False, None
        return True, np.frombuffer(raw, dtype=np.uint8).reshape(self.shape)

    def release(self):
        if self.isOpened():
            self.process.kill()
        self.process.wait(timeout=2)
        self.reader.join(timeout=1)
