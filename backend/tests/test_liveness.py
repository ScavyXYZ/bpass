import asyncio
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from app.access.controller import AccessController
from app.cameras.manager import CameraManager
from app.cameras.worker import CameraWorker
from app.core.config import Config
from app.core.security import Vault
from app.database.seed import seed
from app.database.store import Store, utcnow
from app.events.bus import EventBus
from app.hardware.controller import MockController
from app.verification.manager import VerificationManager
from app.verification.turnstile import Turnstile, resolve_lanes
from app.vision.anti_spoof import MiniFASLiveness, classify, crop_tensor, load_liveness
from app.vision.assets import LIVENESS_ASSETS
from app.vision.engine import Observation, VisionEngine


@pytest.mark.parametrize(
    "scores,expected",
    [
        ([[-5, 9, -5], [-5, 9, -5]], "LIVE"),
        ([[9, -5, -5], [-5, -5, 9]], "SPOOF"),
        ([[-5, 9, -5], [9, -5, -5]], "UNKNOWN"),
        ([[0, 0.1, 0], [0, 0.1, 0]], "UNKNOWN"),
        ([[float("nan"), 1, 0], [1, 0, 0]], "UNKNOWN"),
        ([[1, 0], [1, 0, 0]], "UNKNOWN"),
        ([[-5, 9, -5]], "UNKNOWN"),
    ],
)
def test_liveness_requires_confident_agreement(scores, expected):
    assert classify([np.array(v) for v in scores], 0.9).result == expected


def test_context_crop_keeps_bgr_raw_pixels_and_bounds():
    frame = np.full((120, 160, 3), [12, 34, 56], np.uint8)
    tensor = crop_tensor(frame, [0, 0, 60, 80], 4)
    assert tensor.shape == (1, 3, 80, 80)
    assert tensor.dtype == np.float32
    assert tensor.flags["C_CONTIGUOUS"]
    assert tensor[0, :, 40, 40].tolist() == [12, 34, 56]
    with pytest.raises(ValueError):
        crop_tensor(frame, [-1, 0, 60, 80], 2.7)


def test_missing_or_disabled_pad_fails_closed(tmp_path):
    config = Config(liveness_v2=tmp_path / "missing-v2", liveness_v1se=tmp_path / "missing-v1")
    provider = load_liveness(config)
    assert not provider.status()["available"]
    assert provider.assess(np.zeros((120, 160, 3), np.uint8), [20, 20, 80, 80]).result == "UNKNOWN"
    assert not load_liveness(Config(liveness_enabled=False)).status()["available"]


@pytest.fixture
def manager(tmp_path):
    store = Store(tmp_path / "test.sqlite3")
    seed(store, Config(mode="demo", data_dir=tmp_path))
    vault = Vault(tmp_path / "keys")
    cameras = CameraManager(store, vault)
    values = store.one("SELECT * FROM cameras WHERE id='cam-01'")
    values["source_type"] = "usb"
    worker = CameraWorker(values)
    worker.status = "ONLINE"
    cameras.workers["cam-01"] = worker
    vector = np.ones(128, np.float32)
    vector /= np.linalg.norm(vector)
    model = "controlled-test-model"
    store.insert(
        "consent_records", dict(id="consent", user_id="demo-1", granted_at=utcnow(), policy_version="1.0")
    )
    store.insert(
        "biometric_templates",
        dict(user_id="demo-1", encrypted=vault.encrypt(vector.tobytes()), model=model, created_at=utcnow()),
    )
    hardware = MockController()
    engine = SimpleNamespace(ready=True, model_id=model, similarity=VisionEngine.similarity)
    value = VerificationManager(
        Config(mode="production", data_dir=tmp_path),
        store,
        cameras,
        engine,
        vault,
        AccessController(store),
        hardware,
        EventBus(),
    )
    user = store.one("SELECT * FROM users WHERE id='demo-1'")
    session = value.create(user, "cam-01")
    observation = Observation(
        "VERIFYING",
        "Controlled test observation",
        vector,
        [100, 100, 100, 100],
        100,
        "LIVE",
        0.99,
        0.99,
        "two models agree",
        "test-pad",
        pose=0.0,
    )
    return value, value.active["cam-01"], observation, session["id"]


@pytest.fixture
def lane(manager):
    m, _, obs, _ = manager
    asyncio.run(m.cancel_camera("cam-01", "End manual setup"))
    m.config.turnstile_users = ["FP-1001", "FP-1002"]
    def observe(image):
        obs.pose = 0.22 if gate.count == 1 else 0.0
        return obs

    m.engine.observe = observe
    worker = m.cameras.workers["cam-01"]
    gate = Turnstile(m, "cam-01", "door-1")

    async def frame():
        worker.buffer.publish(np.zeros((2, 2, 3), np.uint8))
        await gate.tick()

    return m, obs, gate, worker, frame


def test_walk_up_one_command_until_clear(lane):
    m, obs, gate, worker, frame = lane

    async def run():
        await frame()
        await gate.tick()
        await frame()
        assert not m.hardware.commands
        await frame()
        for _ in range(5):
            await frame()
        assert len(m.hardware.commands) == 1
        assert worker.verification_state == "ACCESS_GRANTED"
        m.hardware.deadlines.clear()
        empty = Observation("WAITING_FOR_IDENTIFIER", "No face in frame")
        await gate.process(worker, empty, 1)
        await gate.process(worker, empty, 2.1)
        for _ in range(3):
            await frame()
        assert len(m.hardware.commands) == 2

    asyncio.run(run())


@pytest.mark.parametrize(
    "case",
    [
        "ambiguous",
        "unknown",
        "spoof",
        "permission",
        "consent",
        "opt_out",
        "source",
        "manual",
        "uncertain",
        "disabled",
    ],
)
def test_walk_up_denials(lane, case):
    m, obs, gate, worker, frame = lane

    async def run():
        await frame()
        await frame()
        if case == "ambiguous":
            m.store.insert(
                "consent_records", dict(id="c2", user_id="demo-2", granted_at=utcnow(), policy_version="1")
            )
            m.store.execute(
                "INSERT INTO biometric_templates SELECT 'demo-2',encrypted,model,created_at "
                "FROM biometric_templates WHERE user_id='demo-1'"
            )
        elif case == "unknown":
            obs.embedding = -obs.embedding
        elif case == "spoof":
            obs.liveness = "SPOOF"
        elif case == "uncertain":
            obs.liveness = "UNKNOWN"
        elif case == "permission":
            m.store.execute("DELETE FROM permissions WHERE user_id='demo-1'")
        elif case == "consent":
            m.store.execute("UPDATE consent_records SET revoked_at=?", (utcnow(),))
        elif case == "opt_out":
            m.config.turnstile_users = ["FP-1002"]
        elif case == "source":
            worker.config["source_type"] = "file"
        elif case == "manual":
            m.create({"id": "demo-1"}, "cam-01", "enroll")
        elif case == "disabled":
            m.store.execute("UPDATE users SET active=0 WHERE id='demo-1'")
        await frame()
        assert not m.hardware.commands
        assert gate.count == 0
        if case in {"unknown", "spoof", "permission"}:
            first = worker.last_denial_at
            assert first is not None
            await frame()
            assert worker.last_denial_at == first
        if case == "uncertain":
            assert worker.last_denial_at is None

    asyncio.run(run())


@pytest.mark.parametrize("protocol", ["http", "rtsp"])
def test_two_lanes_share_search_but_not_grants(lane, protocol):
    m, obs, gate, worker, frame = lane
    m.store.execute("UPDATE cameras SET source_type='usb' WHERE id='cam-01'")
    m.store.execute("UPDATE cameras SET source_type=? WHERE id='cam-02'", (protocol,))
    lanes = resolve_lanes(m.store, ["cam-01", "Research laboratory"])
    with pytest.raises(ValueError):
        resolve_lanes(m.store, ["cam-01", "Main entrance"])
    other = Turnstile(m, *lanes[1], gallery=gate.gallery)
    ip = CameraWorker(m.store.one("SELECT * FROM cameras WHERE id='cam-02'"))
    ip.status = "ONLINE"
    m.cameras.workers["cam-02"] = ip

    async def run():
        for pose in (0.0, 0.22, 0.0):
            obs.pose = pose
            m.engine.observe = lambda image: obs
            ip.buffer.publish(np.zeros((2, 2, 3), np.uint8))
            await asyncio.gather(frame(), other.tick())
        assert m.hardware.snapshot("door-1")["state"] == "UNLOCKED"
        assert m.hardware.snapshot("door-2")["state"] == "LOCKED"
        assert ip.verification_state == "ACCESS_DENIED"
        entries = m.store.all("SELECT * FROM passages")
        assert len(entries) == 1 and entries[0]["terminal"] == "Main entrance"
        assert m.vault.decrypt(entries[0]["photo"]).startswith(b"\xff\xd8")
        m.store.execute("DELETE FROM biometric_templates")
        assert await other.gallery.refresh()
        assert gate.gallery.match(obs.embedding) is None

    asyncio.run(run())


def test_face_unlock_only_after_three_live_matches(manager):
    value, session, observation, session_id = manager

    async def run():
        for pose in (0.0, 0.22):
            observation.pose = pose
            await value.process(session, observation)
            assert value.hardware.snapshot("door-1")["state"] == "LOCKED"
        observation.pose = 0.0
        await value.process(session, observation)

    asyncio.run(run())
    result = value.get(session_id)
    assert result["state"] == "ACCESS_GRANTED"
    assert result["consecutive_live"] == 3
    assert value.hardware.snapshot("door-1")["state"] == "UNLOCKED"
    assert value.store.one("SELECT method,simulated FROM access_events")["method"] == "face"


def test_unknown_resets_live_sequence_and_never_opens(manager):
    value, session, observation, session_id = manager

    async def run():
        await value.process(session, observation)
        observation.liveness = "UNKNOWN"
        await value.process(session, observation)
        assert session.live_matches == 0
        assert value.get(session_id)["finished_at"] is None
        observation.liveness = "LIVE"
        await value.process(session, observation)
        await value.process(session, observation)

    asyncio.run(run())
    assert value.hardware.snapshot("door-1")["state"] == "LOCKED"


def test_lost_face_clears_stale_match_and_live_evidence(manager):
    value, session, observation, session_id = manager

    async def run():
        await value.process(session, observation)
        await value.process(session, Observation("CHECKING_QUALITY", "No usable face"))

    asyncio.run(run())
    evidence = value.get(session_id)
    assert evidence["face_match"] is None
    assert evidence["similarity"] is None
    assert evidence["liveness"] == "UNKNOWN"
    assert evidence["consecutive_live"] == 0
    assert value.hardware.snapshot("door-1")["state"] == "LOCKED"


@pytest.mark.parametrize("failure", ["spoof", "mismatch", "permission"])
def test_spoof_mismatch_or_revoked_permission_never_opens(manager, failure):
    value, session, observation, session_id = manager
    if failure == "spoof":
        observation.liveness = "SPOOF"
    if failure == "mismatch":
        observation.embedding = -observation.embedding
    if failure == "permission":
        value.store.execute("DELETE FROM permissions WHERE user_id='demo-1'")

    async def run():
        for pose in (0.0, 0.22, 0.0):
            observation.pose = pose
            if session.camera_id not in value.active:
                break
            await value.process(session, observation)

    asyncio.run(run())
    assert value.get(session_id)["state"] in ("LIVENESS_FAILED", "ACCESS_DENIED")
    assert value.hardware.snapshot("door-1")["state"] == "LOCKED"


@pytest.mark.skipif(
    not all((Path("models") / a.name).is_file() for a in LIVENESS_ASSETS), reason="Real PAD weights absent"
)
def test_real_pad_models_load_and_execute_without_synthetic_outcomes():
    provider = MiniFASLiveness(
        Path("models") / LIVENESS_ASSETS[0].name, Path("models") / LIVENESS_ASSETS[1].name
    )
    result = provider.assess(np.full((320, 320, 3), 100, np.uint8), [120, 120, 80, 80])
    assert provider.status()["available"]
    assert result.result in ("LIVE", "SPOOF", "UNKNOWN")
    assert result.score is not None
    assert 0 <= result.score <= 1
    assert result.model_id.startswith("minifas-ensemble:")
    assert "MiniFASNet live scores" in result.reason


@pytest.mark.parametrize("kind", ["enroll", "verify"])
@pytest.mark.parametrize("live", ["LIVE", "UNKNOWN", "SPOOF"])
def test_static_photo_never_registers_or_unlocks(manager, kind, live):
    m, session, obs, _ = manager
    session.kind = kind
    obs.liveness = live
    obs.pose = 0.01
    before = m.store.one("SELECT encrypted FROM biometric_templates WHERE user_id='demo-1'")

    async def run():
        for _ in range(12):
            session.last_sample_at = 0
            await m.process(session, obs)

    asyncio.run(run())
    assert not m.hardware.commands
    assert before == m.store.one("SELECT encrypted FROM biometric_templates WHERE user_id='demo-1'")


def test_enroll_requires_motion_and_three_live_samples(manager):
    m, session, obs, _ = manager
    session.kind = "enroll"
    m.store.execute("DELETE FROM biometric_templates")

    async def run():
        for pose in (0.0, -0.22, 0.0):
            obs.pose = pose
            session.last_sample_at = 0
            await m.process(session, obs)

    asyncio.run(run())
    assert m.store.one("SELECT user_id FROM biometric_templates")["user_id"] == "demo-1"
    assert not m.hardware.commands


def test_rigid_photo_motion_and_stale_gestures():
    from app.vision.motion import HeadTurn, nose_offset

    check = HeadTurn()
    obs = Observation("VERIFYING", "test", np.ones(128), liveness="LIVE")
    shape = np.array([[0, 0], [40, 0], [20, 25]], dtype=float)
    for i in range(32):
        a = i * 0.15
        rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
        obs.pose = nose_offset((shape @ rot) * (1 + i / 20) + i * 4)
        assert not check.check(obs, i / 8)
    obs.pose = 0.23
    assert not check.check(obs, 4.0)
    obs.pose = 0
    assert not check.check(obs, 5.0)
