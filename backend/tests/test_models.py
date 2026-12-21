import hashlib
import importlib.util
import io
import os
from pathlib import Path
from urllib.error import URLError

import cv2
import numpy as np
import pytest

from app.core.config import Config
from app.vision.assets import ModelAsset, SFACE, YUNET, validate_asset
from app.vision.engine import VisionEngine

ROOT = Path(__file__).resolve().parents[2]


def test_camera_scale_and_quality_feedback(tmp_path):
    from types import SimpleNamespace

    engine = VisionEngine(Config(detector=tmp_path / "none"))
    face = np.array([[80, 80, 160, 160] + [0] * 10 + [0.99]], np.float32)
    engine.detector = SimpleNamespace(setInputSize=lambda size: None, detect=lambda img: (None, face))
    engine.recognizer = SimpleNamespace(alignCrop=lambda img, f: img, feature=lambda img: np.ones(128))
    base = np.random.default_rng(2).normal(120, 12, (320, 320)).astype(np.uint8)
    base = cv2.cvtColor(base, cv2.COLOR_GRAY2BGR)
    large = cv2.resize(base, (1280, 1280), interpolation=cv2.INTER_LINEAR)
    assert engine.observe(base).embedding is not None
    assert engine.observe(large).embedding is not None
    assert engine.observe(cv2.GaussianBlur(large, (51, 51), 10)).reason == "Face blurred"
    assert engine.observe(np.zeros_like(base)).reason == "Too dark"
    assert engine.observe(np.full_like(base, 245)).reason == "Too bright"


def test_upscaled_face_retains_detail_at_recognition_scale(tmp_path):
    from types import SimpleNamespace

    from app.vision.liveness import LivenessAssessment

    # A low-resolution feed can be interpolated by the phone driver.
    # Keep the original BGR image and box for both anti-spoof models.
    engine = VisionEngine(Config(detector=tmp_path / "missing"))
    face = np.array([[80, 80, 160, 160] + [0] * 10 + [0.99]], np.float32)
    engine.detector = SimpleNamespace(detect=lambda img: (None, face))
    engine.recognizer = SimpleNamespace(alignCrop=lambda img, f: img, feature=lambda img: np.ones(128))
    base = np.random.default_rng(19).normal(120, 12, (80, 80)).astype(np.uint8)
    image = cv2.cvtColor(cv2.resize(base, (640, 640), interpolation=cv2.INTER_CUBIC), cv2.COLOR_GRAY2BGR)
    calls = []

    def assess(frame, box):
        calls.append((frame is image, box))
        return LivenessAssessment("SPOOF")

    engine.liveness = SimpleNamespace(assess=assess)
    obs = engine.observe(image)
    assert obs.embedding is not None and obs.liveness == "SPOOF"
    assert calls == [(True, [160, 160, 320, 320])]


def test_mirrored_views_are_one_observation_with_original_pad(tmp_path):
    from types import SimpleNamespace

    from app.vision.liveness import LivenessAssessment

    engine = VisionEngine(Config(detector=tmp_path / "missing"))
    image = np.random.default_rng(4).integers(0, 256, (1024, 1024, 3), dtype=np.uint8)
    box = np.array([[64, 64, 128, 128] + [0] * 10 + [0.99]], np.float32)
    views, checks = [], []

    def describe(view):
        views.append(view.copy())
        return np.array([3, 0] if len(views) == 1 else [0, 4], dtype=np.float32)

    def assess(frame, bounds):
        checks.append((frame is image, bounds))
        return LivenessAssessment("SPOOF")

    engine.detector = SimpleNamespace(detect=lambda img: (None, box))
    engine.recognizer = SimpleNamespace(alignCrop=lambda img, f: img[:112, :112], feature=describe)
    engine.liveness = SimpleNamespace(assess=assess)
    obs = engine.observe(image)
    assert len(views) == 2
    np.testing.assert_array_equal(views[0][:, ::-1], views[1])
    np.testing.assert_allclose(obs.embedding, [0.6, 0.8])
    assert checks == [(True, [256, 256, 512, 512])]
    assert obs.liveness == "SPOOF"


spec = importlib.util.spec_from_file_location("facepass_model_installer", ROOT / "scripts/install_models.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


def asset_for(data: bytes) -> ModelAsset:
    return ModelAsset("test.onnx", hashlib.sha256(data).hexdigest(), len(data), "test-only", "fixture")


def test_installer_verifies_complete_download_and_leaves_no_partial(tmp_path, monkeypatch):
    data = b"controlled ONNX test payload"
    asset = asset_for(data)
    monkeypatch.setattr(installer.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(data))
    target = installer.install_asset(asset, tmp_path)
    assert target.read_bytes() == data
    assert validate_asset(target, asset) == asset.sha256
    assert not list(tmp_path.glob("*.part"))


def test_installer_rejects_modified_bytes_and_never_publishes_them(tmp_path, monkeypatch):
    asset = asset_for(b"valid-content")
    monkeypatch.setattr(installer.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(b"other-content"))
    with pytest.raises(ValueError, match="SHA-256"):
        installer.install_asset(asset, tmp_path)
    assert not (tmp_path / asset.name).exists()
    assert not list(tmp_path.glob("*.part"))


def test_installer_preserves_existing_invalid_user_file(tmp_path):
    asset = asset_for(b"valid-content")
    target = tmp_path / asset.name
    target.write_bytes(b"user-file")
    with pytest.raises(ValueError):
        installer.install_asset(asset, tmp_path)
    assert target.read_bytes() == b"user-file"


def test_installer_network_denial_cleans_partial_file(tmp_path, monkeypatch):
    def denied(*args, **kwargs):
        raise URLError("network disabled")

    monkeypatch.setattr(installer.urllib.request, "urlopen", denied)
    with pytest.raises(URLError):
        installer.install_asset(asset_for(b"payload"), tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_installer_can_import_verified_local_weights_without_network(tmp_path, monkeypatch):
    asset = asset_for(b"valid-content")
    source = tmp_path / "source"
    source.mkdir()
    (source / asset.name).write_bytes(b"valid-content")

    def forbidden(*args, **kwargs):
        raise AssertionError("Offline import must not use the network")

    monkeypatch.setattr(installer.urllib.request, "urlopen", forbidden)
    assert installer.install_asset(asset, tmp_path / "installed", source).read_bytes() == b"valid-content"


def test_missing_models_report_unavailable_provider_and_no_model_id(tmp_path):
    engine = VisionEngine(Config(detector=tmp_path / "missing.onnx", recognizer=tmp_path / "missing2.onnx"))
    assert not engine.ready
    assert engine.status()["provider"] == "UNAVAILABLE"
    assert engine.model_id is None
    assert engine.observe(np.zeros((320, 320, 3), np.uint8)).state == "ERROR"


def test_git_lfs_pointer_cannot_be_loaded_as_weights(tmp_path):
    path = tmp_path / YUNET.name
    path.write_text("version https://git-lfs.github.com/spec/v1\noid sha256:invalid")
    with pytest.raises(ValueError, match="Git LFS"):
        validate_asset(path, YUNET)


@pytest.mark.skipif(
    not all((ROOT / "models" / a.name).is_file() for a in (YUNET, SFACE)),
    reason="Actual YuNet/SFace weights not installed",
)
def test_real_models_warmup_and_blank_frame():
    engine = VisionEngine(
        Config(detector=ROOT / "models" / YUNET.name, recognizer=ROOT / "models" / SFACE.name)
    )
    assert engine.ready, engine.error
    assert engine.model_id == "sface:" + SFACE.sha256
    result = engine.observe(np.zeros((720, 1280, 3), np.uint8))
    assert result.embedding is None
    assert result.state == "WAITING_FOR_IDENTIFIER"


@pytest.mark.skipif(
    not (os.getenv("FACEPASS_TEST_REFERENCE") and os.getenv("FACEPASS_TEST_CONSENT") == "true"),
    reason="No explicitly consented face image provided",
)
def test_real_consented_face_self_comparison():
    engine = VisionEngine(
        Config(detector=ROOT / "models" / YUNET.name, recognizer=ROOT / "models" / SFACE.name)
    )
    assert engine.ready, engine.error
    image = cv2.imread(os.environ["FACEPASS_TEST_REFERENCE"])
    assert image is not None
    first, second = engine.observe(image), engine.observe(image)
    assert first.embedding is not None, first.reason
    assert second.embedding is not None, second.reason
    assert first.embedding.shape == (128,)
    assert np.isclose(engine.similarity(first.embedding, second.embedding), 1, atol=1e-5)
    assert first.liveness in ("LIVE", "SPOOF", "UNKNOWN")
