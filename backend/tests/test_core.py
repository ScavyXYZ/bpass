import asyncio
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.access.controller import AccessController
from app.cameras.buffer import LatestFrameBuffer
from app.core.security import Vault, password_hash, password_matches
from app.events.bus import EventBus
from app.hardware.controller import MockController
from app.vision.engine import VisionEngine
from conftest import completed, enrolled


def test_password_hash_and_wrong_password():
    digest = password_hash("secret password")
    assert password_matches("secret password", digest)
    assert not password_matches("wrong", digest)
    assert digest != "secret password"


def test_encrypted_template_survives_reopen(tmp_path):
    vault = Vault(tmp_path)
    encrypted = vault.encrypt(b"sensitive-template")
    assert b"sensitive-template" not in encrypted
    assert Vault(tmp_path).decrypt(encrypted) == b"sensitive-template"


def test_latest_frame_buffer_is_bounded_and_does_not_copy():
    buffer = LatestFrameBuffer()
    for n in range(1000):
        frame = np.full((3, 3, 3), n % 255, np.uint8)
        buffer.publish(frame)
    assert buffer.latest().sequence == 1000
    assert buffer.latest().image is frame
    assert buffer.replaced == 999
    buffer.clear()
    assert buffer.latest() is None


def test_event_bus_drops_old_messages_without_growing():
    bus = EventBus()
    queue = bus.subscribe()
    for n in range(1000):
        bus.publish("test", {"n": n})
    assert queue.qsize() == 64
    assert bus.dropped == 936


def test_hardware_command_replay_and_expiry():
    async def run():
        hardware = MockController()
        await hardware.unlock("door", 1, "command")
        deadline = hardware.deadlines["door"]
        await hardware.unlock("door", 10, "command")
        assert hardware.deadlines["door"] == deadline
        assert hardware.snapshot("door")["state"] == "UNLOCKED"
        hardware.deadlines["door"] = 0
        assert hardware.snapshot("door")["state"] == "LOCKED"

    asyncio.run(run())


def test_permission_requires_verification_and_correct_door(client):
    access = AccessController(client.app.state.runtime.store)
    assert access.decide("demo-1", "door-1", True)[0]
    assert not access.decide("demo-1", "door-2", True)[0]
    assert not access.decide("demo-1", "door-1", False)[0]


def test_expired_permission_and_schedule(client):
    store = client.app.state.runtime.store
    access = AccessController(store)
    store.execute(
        "UPDATE permissions SET expires_at=? WHERE user_id='demo-1'",
        ((datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(),),
    )
    assert not access.decide("demo-1", "door-1", True)[0]
    store.insert(
        "access_schedules", dict(id="night", name="Night", weekdays="0", start_minute=0, end_minute=10)
    )
    store.execute("UPDATE permissions SET expires_at=NULL,schedule_id='night' WHERE user_id='demo-1'")
    assert not access.decide("demo-1", "door-1", True, datetime(2026, 12, 7, 12, tzinfo=timezone.utc))[0]


def test_database_foreign_keys_and_constraints(client):
    import sqlite3

    store = client.app.state.runtime.store
    with pytest.raises(sqlite3.IntegrityError):
        store.insert("permissions", dict(id="broken", user_id="missing", access_point_id="door-1"))
    assert [r["version"] for r in store.all("SELECT version FROM schema_migrations ORDER BY version")] == [
        "001_initial",
        "002_verification_evidence",
        "003_liveness_evidence",
        "004_gallery",
        "005_passages",
        "006_terminal_removal",
        "007_payments",
        "008_bidirectional",
    ]


def test_schema_changes_and_data_rollback_together(client):
    store = client.app.state.runtime.store
    with pytest.raises(RuntimeError):
        with store.transaction() as db:
            db.execute("CREATE TABLE rollback_probe (id TEXT)")
            db.execute("INSERT INTO rollback_probe VALUES ('temporary')")
            raise RuntimeError("Interrupted migration")
    assert store.one("SELECT name FROM sqlite_master WHERE name='rollback_probe'") is None


def test_group_permission_works_without_individual_grant(client):
    group = client.post("/api/groups", json={"name": "Laboratory staff"}).json()
    assert client.put(f"/api/groups/{group['id']}/members/demo-1").status_code == 200
    client.delete("/api/permissions/permission-1")
    assert (
        client.post(
            "/api/permissions", json={"group_id": group["id"], "access_point_id": "door-1"}
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/verification",
            json={"identifier": "FP-1001", "camera_id": "cam-01", "method": "pin", "pin": "123451"},
        ).json()["state"]
        == "ACCESS_GRANTED"
    )


def test_concurrent_session_starts_keep_one_session_per_camera(client):
    from concurrent.futures import ThreadPoolExecutor

    store = client.app.state.runtime.store
    store.insert(
        "consent_records",
        dict(
            id="concurrent-consent",
            user_id="demo-1",
            granted_at="2026-12-07T00:00:00+00:00",
            policy_version="1.0",
        ),
    )
    manager = client.app.state.runtime.verification
    user = store.one("SELECT * FROM users WHERE id='demo-1'")

    def start():
        try:
            manager.create(user, "cam-01", "enroll")
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda _: start(), range(8)))
    assert sum(results) == 1


@pytest.mark.parametrize(
    "count,expected", [(0, "WAITING_FOR_IDENTIFIER"), (1, "CHECKING_QUALITY"), (2, "CHECKING_QUALITY")]
)
def test_quality_pipeline_handles_no_face_multiple_and_blur(tmp_path, count, expected):
    from types import SimpleNamespace
    from app.core.config import Config

    engine = VisionEngine(Config(data_dir=tmp_path))

    class Detector:
        def setInputSize(self, shape):
            assert shape == (320, 320)

        def detect(self, image):
            face = np.array(
                [100, 100, 100, 100, 120, 120, 170, 120, 150, 150, 130, 180, 170, 180, 0.99], dtype=np.float32
            )
            return None, np.stack([face] * count) if count else None

    engine.detector = Detector()
    engine.recognizer = SimpleNamespace()
    observation = engine.observe(np.full((320, 320, 3), 100, np.uint8))
    assert observation.state == expected
    assert observation.embedding is None


def test_similarity_is_one_to_one():
    a = np.array([1, 0], dtype=np.float32)
    assert VisionEngine.similarity(a, a) == 1
    assert VisionEngine.similarity(a, -a) == -1


@pytest.mark.parametrize(
    "scenario,state",
    [
        ("match", "ACCESS_GRANTED"),
        ("mismatch", "ACCESS_DENIED"),
        ("spoof", "LIVENESS_FAILED"),
        ("uncertain", "VERIFICATION_FAILED"),
    ],
)
def test_enrollment_verification_and_spoof_states(client, scenario, state):
    enrolled(client)
    response = client.post(
        "/api/verification", json={"identifier": "FP-1001", "camera_id": "cam-01", "demo_result": scenario}
    )
    assert response.status_code == 201, response.text
    row = completed(client, response.json()["id"])
    assert row["state"] == state
    assert client.get("/api/events").json()["items"][0]["simulated"] == 1
    door = next(p for p in client.get("/api/hardware").json() if p["id"] == "door-1")
    assert door["state"] == ("UNLOCKED" if scenario == "match" else "LOCKED")


def test_revoked_consent_deletes_template(client):
    enrolled(client)
    assert client.delete("/api/enrollment/demo-1").status_code == 200
    assert (
        client.app.state.runtime.store.one("SELECT * FROM biometric_templates WHERE user_id='demo-1'") is None
    )
    result = client.post("/api/verification", json={"identifier": "FP-1001", "camera_id": "cam-01"})
    assert result.status_code == 422


def test_pin_without_biometrics_and_permission_revocation(client):
    body = {"identifier": "FP-1001", "camera_id": "cam-01", "method": "pin", "pin": "123451"}
    assert client.post("/api/verification", json=body).json()["state"] == "ACCESS_GRANTED"
    client.delete("/api/permissions/permission-1")
    assert client.post("/api/verification", json=body).json()["state"] == "ACCESS_DENIED"


def test_delete_personal_data(client):
    enrolled(client)
    client.post(
        "/api/verification",
        json={"identifier": "FP-1001", "camera_id": "cam-01", "method": "pin", "pin": "123451"},
    )
    assert client.delete("/api/users/demo-1").status_code == 200
    store = client.app.state.runtime.store
    for table in (
        "biometric_templates",
        "consent_records",
        "permissions",
        "verification_sessions",
        "access_events",
    ):
        assert not store.one(f"SELECT * FROM {table} WHERE user_id='demo-1'")
