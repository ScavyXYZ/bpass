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


@pytest.mark.parametrize(
    "wide,detail,expected,calls",
    [
        ((9, 9), (9, 9), "LIVE", 4),
        ((9, 9), (9, -9), "UNKNOWN", 4),
        ((9, 9), (-9, -9), "SPOOF", 4),
        ((-9, -9), (9, 9), "SPOOF", 2),
        ((9, -9), (9, 9), "UNKNOWN", 2),
        ((0, 0), (9, 9), "UNKNOWN", 2),
        ((9, float("nan")), (9, 9), "UNKNOWN", 2),
    ],
)
def test_large_crop_requires_context_and_two_detail_votes(wide, detail, expected, calls):
    provider = MiniFASLiveness.__new__(MiniFASLiveness)
    provider.model_id = "fixture"
    provider.threshold = 0.90
    values = iter((*wide, *detail))
    inputs = []

    def predict(_, tensors):
        inputs.append(tensors["x"])
        value = next(values)
        return [np.array([[0, value, -9]], dtype=np.float32)]

    session = SimpleNamespace(get_inputs=lambda: [SimpleNamespace(name="x")], run=predict)
    provider.sessions = [session, session]
    image = np.random.default_rng(8).integers(0, 256, (1280, 960, 3), dtype=np.uint8)
    result = provider.assess(image, [240, 300, 480, 640])
    assert result.result == expected
    assert len(inputs) == calls
    if calls == 4:
        assert not np.array_equal(inputs[2], inputs[3])
    inputs.clear()
    values = iter((9, 9))
    provider.assess(image[:720], [240, 100, 480, 480])
    assert len(inputs) == 2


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


def fresh_observation(obs, index):
    # Distinct frame vectors from a stationary face with no head gesture.
    from dataclasses import replace

    vector = obs.embedding.copy()
    vector[0] += 0.0001 * index
    return replace(obs, embedding=vector, pose=0.0)


@pytest.fixture
def lane(manager):
    m, _, obs, _ = manager
    asyncio.run(m.cancel_camera("cam-01", "End manual setup"))
    m.config.turnstile_users = ["FP-1001", "FP-1002"]
    sequence = 0

    def observe(image):
        nonlocal sequence
        sequence += 1
        return fresh_observation(obs, sequence)

    m.engine.observe = observe
    worker = m.cameras.workers["cam-01"]
    gate = Turnstile(m, "cam-01", "door-1")

    async def frame():
        worker.buffer.publish(np.zeros((2, 2, 3), np.uint8))
        await gate.tick()

    return m, obs, gate, worker, frame


def test_classic_lane_needs_three_live_matches(lane):
    m, obs, gate, _, frame = lane
    m.config.classic_checks = True
    gate.reset()
    obs.liveness_score = 0.92

    async def run():
        await frame()
        await frame()
        assert not m.hardware.commands
        await frame()
        assert len(m.hardware.commands) == 1

    asyncio.run(run())


@pytest.mark.parametrize("live", ["UNKNOWN", "LIVE", "SPOOF"])
def test_classic_enrollment_without_motion(manager, live):
    m, session, obs, _ = manager
    m.config.classic_checks = True
    session.kind = "enroll"
    m.store.execute("DELETE FROM biometric_templates")
    obs.liveness = live

    async def run():
        for i in range(3):
            session.last_sample_at = 0
            await m.process(session, fresh_observation(obs, i))

    asyncio.run(run())
    assert bool(m.store.one("SELECT user_id FROM biometric_templates")) == (live != "SPOOF")
    assert not m.hardware.commands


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
        for _ in range(m.config.passive_frames):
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
        for _ in range(m.config.passive_frames - 1):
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
        for _ in range(m.config.passive_frames):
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


def test_face_unlock_after_distinct_live_matches_without_turn(manager):
    value, session, observation, session_id = manager

    async def run():
        for i in range(value.config.passive_frames - 1):
            await value.process(session, fresh_observation(observation, i))
            assert value.hardware.snapshot("door-1")["state"] == "LOCKED"
        await value.process(session, fresh_observation(observation, value.config.passive_frames))

    asyncio.run(run())
    result = value.get(session_id)
    assert result["state"] == "ACCESS_GRANTED"
    assert result["consecutive_live"] == value.config.passive_frames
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
        for i in range(value.config.passive_frames):
            if session.camera_id not in value.active:
                break
            await value.process(session, fresh_observation(observation, i))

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


def test_passive_confirmation_rejects_replays_gaps_and_weak_scores(manager):
    from app.vision.passive import PassivePresence

    _, _, obs, _ = manager
    check = PassivePresence()
    for i in range(12):
        assert check.push(fresh_observation(obs, i % 2), i / 10) <= 2
    assert check.push(obs, 3.0) == 1
    for score in [None, 0.89, float("nan"), 1.1]:
        weak = fresh_observation(obs, 2)
        weak.liveness_score = score
        assert check.push(weak, 3.1) == 0
    assert check.push(obs, 3.2) == 1


@pytest.mark.parametrize(
    "scores,interval,expected",
    [
        ([0.99, 0.95, 0.91, 0.97, 0.93], 0.16, False),
        ([0.953, 0.983, 0.991, 0.962, 0.936, 0.906], 1 / 6, False),
        ([0.996, 0.997, 0.966, 0.909, 0.952, 0.970], 1 / 6, False),
        ([0.96, 0.99, 0.95, 0.91, 0.97, 0.96], 0.125, True),
        ([0.99, 0.95, 0.91, 0.97, 0.93], 0.08, False),
        ([0.99, 0.95, 0.91, 0.97, 0.93, 0.98, 0.96], 0.08, False),
        ([0.97] * 4 + [0.99] + [0.96] * 4, 0.08, False),
        ([0.99, 0.91, 0.91, 0.91, 0.91], 0.16, False),
        ([0.98] * 8, 0.125, False),
        ([0.99, 0.98, 0.89, 0.99, 0.96], 0.125, False),
        ([0.99] + [0.96] * 5, 0.125, False),
    ],
)
def test_passive_window(manager, scores, interval, expected):
    from app.vision.passive import PassivePresence

    _, session, obs, _ = manager
    session.passive = PassivePresence()
    for i, score in enumerate(scores):
        sample = fresh_observation(obs, i)
        sample.liveness_score = score
        session.passive.push(sample, i * interval)
    assert session.passive.confirmed(5) is expected
    assert not session.passive.confirmed(10)


@pytest.mark.parametrize("bad", ["SPOOF", "UNKNOWN"])
def test_passive_window_resets_on_model_disagreement(manager, bad):
    from app.vision.passive import PassivePresence

    _, session, obs, _ = manager
    session.passive = PassivePresence()
    for i in range(5):
        sample = fresh_observation(obs, i)
        if i == 3:
            sample.liveness = bad
        session.passive.push(sample, i / 8)
    assert not session.passive.confirmed(5)


def test_continuous_live_window_unlocks_without_pose_change(lane):
    import time

    manager, obs, gate, worker, _ = lane

    async def run():
        start = time.monotonic() - 0.625
        for i, score in enumerate([0.96, 0.91, 0.995, 0.97, 0.94, 0.98]):
            sample = fresh_observation(obs, i)
            sample.liveness_score = score
            assert not manager.hardware.commands
            await gate.process(worker, sample, start + i * 0.125)
        assert worker.verification_state == "ACCESS_GRANTED"
        assert len(manager.hardware.commands) == 1

    asyncio.run(run())


def test_checkout_still_requires_strong_scores_on_every_frame(manager):
    from app.vision.passive import PassivePresence

    _, _, obs, _ = manager
    entry, checkout = PassivePresence(), PassivePresence(strict=True)
    for i, score in enumerate([0.99, 0.99, 0.99, 0.97, 0.99, 0.99]):
        sample = fresh_observation(obs, i)
        sample.liveness_score = score
        for check in (entry, checkout):
            check.push(sample, i * 0.125)
    assert entry.confirmed(5)
    assert not checkout.confirmed(5)
    for i in range(6, 9):
        checkout.push(fresh_observation(obs, i), i * 0.16)
    assert checkout.confirmed(5)
