import io
import sys
from types import SimpleNamespace

import pytest

from app.cameras import droidcam


def test_release_and_latest_frame(monkeypatch):
    process = SimpleNamespace(stdout=io.BytesIO(bytes(range(12)) + bytes([0, 135, 0]) * 2 + b"x"), poll=lambda: 0, wait=lambda timeout: 0)
    monkeypatch.setattr(droidcam.subprocess, "Popen", lambda *a, **kw: process)
    capture = droidcam.DroidCamCapture("ffmpeg", 2, 1)
    capture.reader.join(timeout=1)
    ok, frame = capture.read()
    assert ok and frame.shape == (1, 2, 3)
    assert frame.tobytes() == bytes(range(6, 12))
    capture.release()
    assert process.stdout.closed


def test_select_droidcam_by_name_and_index(monkeypatch):
    devices = [SimpleNamespace(index=0, name="Integrated"), SimpleNamespace(index=5, name="DroidCam Video")]
    module = SimpleNamespace(enumerate_cameras=lambda api: devices)
    monkeypatch.setitem(sys.modules, "cv2_enumerate_cameras", module)
    monkeypatch.setattr(droidcam.shutil, "which", lambda _: "ffmpeg")
    monkeypatch.setattr(droidcam, "DroidCamCapture", lambda *args: args)
    assert droidcam.open_droidcam(0, 640, 480) is None
    assert droidcam.open_droidcam(5, 640, 480) == ("ffmpeg", 640, 480)
    devices.append(SimpleNamespace(index=6, name="DroidCam Video"))
    with pytest.raises(RuntimeError):
        droidcam.open_droidcam(5, 640, 480)
