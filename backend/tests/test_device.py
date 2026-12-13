import json
import os
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pytest

from app.core.config import Config
from app.vision import runtime
from app.vision.engine import VisionEngine


def test_cpu_runtime_rejects_explicit_cuda(monkeypatch):
    monkeypatch.setattr(ort, "get_available_providers", lambda: [runtime.CPU])
    with pytest.raises(RuntimeError, match="CUDA unavailable"):
        runtime.create_session(Path("unused"), "cuda", None, 112, 128)


def test_auto_fallback_and_forced_cpu(monkeypatch):
    monkeypatch.setattr(ort, "get_available_providers", lambda: [runtime.CUDA, runtime.CPU])
    attempts = []

    def missing_dll(directory):
        attempts.append(directory)
        raise OSError("Missing CUDA library")

    monkeypatch.setattr(runtime, "preload", missing_dll)
    model = Config().recognizer
    if not model.is_file():
        pytest.skip("SFace weights absent")
    for device in ("cpu", "auto"):
        session = runtime.create_session(model, device, None, 112, 128)
        assert session.get_providers()[0] == runtime.CPU
    assert attempts == [None]
    with pytest.raises(OSError, match="Missing CUDA"):
        runtime.create_session(model, "cuda", None, 112, 128)


@pytest.mark.skipif(os.getenv("FACEPASS_TEST_CUDA") != "1", reason="Opt-in GPU integration test")
def test_cuda_kernels_and_cpu_parity(tmp_path, monkeypatch):
    cpu = VisionEngine(Config(device="cpu"))
    original = ort.SessionOptions

    def profiling_options():
        options = original()
        options.enable_profiling = True
        options.profile_file_prefix = str(tmp_path / f"profile-{len(profiles)}")
        profiles.append(options.profile_file_prefix)
        return options

    profiles = []
    monkeypatch.setattr(ort, "SessionOptions", profiling_options)
    gpu = VisionEngine(Config(device="cuda"))
    for engine in (cpu, gpu):
        assert engine.ready and engine.liveness.status()["available"], engine.status()
    assert gpu.embedding.provider == runtime.CUDA
    assert gpu.liveness.status()["provider"] == runtime.CUDA
    rng = np.random.default_rng(123)
    for size, reference, accelerated in zip(
        (112, 80, 80),
        [cpu.embedding.session, *cpu.liveness.sessions],
        [gpu.embedding.session, *gpu.liveness.sessions],
        strict=True,
    ):
        for _ in range(3):
            x = rng.uniform(0, 255, (1, 3, size, size)).astype(np.float32)
            feed = {reference.get_inputs()[0].name: x}
            expected = reference.run(None, feed)[0]
            actual = accelerated.run(None, feed)[0]
            np.testing.assert_allclose(actual, expected, atol=2e-4, rtol=1e-4)
        events = json.loads(Path(accelerated.end_profiling()).read_text(encoding="utf-8"))
        assert any(
            e.get("args", {}).get("provider") == runtime.CUDA and "Conv" in e["args"].get("op_name", "")
            for e in events
        )
