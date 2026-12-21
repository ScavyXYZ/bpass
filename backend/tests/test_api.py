import time

from fastapi.testclient import TestClient

from app.core.config import Config
from app.main import create_app


def test_auto_code_retries_collision_and_survives_edit(client, monkeypatch):
    codes = iter([123456, 123456, 234567])
    monkeypatch.setattr("app.api.routes.secrets.randbelow", lambda limit: next(codes))
    for expected in ("223456", "334567"):
        response = client.post("/api/users", json={"name": "Same name"})
        assert response.status_code == 201
        user = response.json()
        assert user["identifier"] == expected
        assert client.put("/api/users/" + user["id"], json={"name": "Updated"}).is_success
        stored = client.app.state.runtime.store.one("SELECT identifier FROM users WHERE id=?", (user["id"],))
        assert stored["identifier"] == expected


def test_enrollment_waits_for_good_frames_and_can_cancel(client, monkeypatch):
    from app.vision.engine import Observation

    manager = client.app.state.runtime.verification
    monkeypatch.setattr(
        manager, "demo_observation", lambda session: Observation("CHECKING_QUALITY", "Face blurred")
    )
    body = {"user_id": "demo-1", "camera_id": "cam-01", "consent": True}
    sid = client.post("/api/enrollment", json=body).json()["id"]
    manager.active["cam-01"].started -= 18
    time.sleep(0.35)
    status = client.get("/api/verification/" + sid).json()
    assert status["samples"] == 0 and status["reason"] == "Face blurred"
    assert client.post(f"/api/enrollment/{sid}/cancel").is_success
    assert not manager.store.one("SELECT * FROM biometric_templates WHERE user_id='demo-1'")
    assert client.post("/api/enrollment", json=body).status_code == 201


def test_terminal_removal_keeps_passage_and_releases_camera(client):
    from conftest import enrolled, completed

    enrolled(client)
    body = {"identifier": "FP-1001", "camera_id": "cam-01"}
    session = client.post("/api/verification", json=body).json()
    assert completed(client, session["id"])["state"] == "ACCESS_GRANTED"
    before = client.get("/api/passages").json()["items"][0]
    path = "/api/access-points/door-1"
    rt = client.app.state.runtime
    rt.hardware.mock.deadlines.clear()
    assert client.delete(path).status_code == 200
    assert client.delete(path).status_code == 404
    assert not any(p["id"] == "door-1" for p in client.get("/api/access-points").json())
    assert not any(p["access_point_id"] == "door-1" for p in client.get("/api/permissions").json())
    assert rt.cameras.workers["cam-01"].config["access_point_id"] is None
    assert client.get("/api/passages?point=door-1").json()["items"] == [before]
    assert client.get("/api/passages/" + before["id"] + "/photo").content.startswith(b"\xff\xd8")
    assert client.post(path + "/unlock").status_code == 404
    assert client.put(path, json={"name": "old"}).status_code == 404
    assert (
        client.post("/api/permissions", json={"user_id": "demo-1", "access_point_id": "door-1"}).status_code
        == 404
    )
    assert client.post("/api/cameras", json={"name": "x", "access_point_id": "door-1"}).status_code == 404
    assert not rt.store.all("PRAGMA foreign_key_check")
    assert (
        client.post(
            "/api/users", json={"identifier": "stale", "name": "Test", "terminal_ids": ["door-1"]}
        ).status_code
        == 404
    )
    assert not rt.store.one("SELECT id FROM users WHERE identifier='stale'")
    assert any(p["id"] == "door-1" for p in client.get("/api/passage-terminals").json())


def test_auth_required_and_csrf_header(client):
    assert client.get("/api/system").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/cameras").status_code == 401
    assert (
        client.post("/api/auth/login", json={"identifier": "admin", "password": "wrong"}).status_code == 401
    )
    assert (
        client.post(
            "/api/auth/login",
            headers={"X-FacePass-Client": ""},
            json={"identifier": "admin", "password": "wrong"},
        ).status_code
        == 403
    )


def test_viewer_cannot_mutate(client):
    result = client.post(
        "/api/users",
        json={
            "name": "Read only",
            "identifier": "viewer",
            "role_id": "viewer",
            "password": "Viewer-Password-123",
        },
    )
    assert result.status_code == 201
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"identifier": "viewer", "password": "Viewer-Password-123"})
    assert client.get("/api/cameras").status_code == 200
    assert client.get("/api/system/board").status_code == 403
    assert client.post("/api/cameras", json={"name": "Camera"}).status_code == 403
    assert client.post("/api/access-points/door-1/unlock").status_code == 403


def test_four_cameras_dynamic_lifecycle_and_jpeg(client):
    assert len(client.get("/api/cameras").json()) == 4
    jpeg = client.get("/api/cameras/cam-01/snapshot")
    assert jpeg.status_code == 200
    assert jpeg.content.startswith(b"\xff\xd8")
    new = client.post("/api/cameras", json={"name": "New camera", "source": "5", "access_point_id": "door-1"})
    assert new.status_code == 201
    key = new.json()["id"]
    assert client.post(f"/api/cameras/{key}/stop").status_code == 200
    assert next(c for c in client.get("/api/cameras").json() if c["id"] == key)["status"] == "DISABLED"
    assert client.post(f"/api/cameras/{key}/start").status_code == 200
    assert client.delete(f"/api/cameras/{key}").status_code == 200


def test_one_camera_offline_does_not_affect_others(client):
    assert client.post("/api/demo/cameras/cam-01/disconnect").status_code == 200
    time.sleep(0.2)
    states = client.get("/api/cameras").json()
    assert states[0]["status"] == "OFFLINE"
    assert all(c["status"] == "ONLINE" for c in states[1:])
    client.post("/api/demo/cameras/cam-01/reconnect")
    time.sleep(0.2)
    assert client.get("/api/cameras").json()[0]["status"] == "ONLINE"


def test_invalid_camera_source_is_isolated(client):
    result = client.post(
        "/api/cameras", json={"name": "Broken", "source_type": "file", "source": "nonexistent-file.avi"}
    )
    assert result.status_code == 201
    time.sleep(0.2)
    states = client.get("/api/cameras").json()
    broken = next(c for c in states if c["id"] == result.json()["id"])
    assert broken["status"] == "ERROR"
    assert all(c["status"] == "ONLINE" for c in states if c["id"].startswith("cam-"))
    assert client.get("/health").status_code == 200


def test_validation_and_duplicate_identifier(client):
    assert client.post("/api/cameras", json={"name": "bad", "capture_fps": 1000}).status_code == 422
    assert (
        client.post(
            "/api/cameras", json={"name": "bad", "source_type": "usb", "source": "invalid"}
        ).status_code
        == 422
    )
    assert client.post("/api/users", json={"name": "Duplicate", "identifier": "admin"}).status_code == 409
    assert (
        client.post(
            "/api/permissions",
            json={"user_id": "demo-1", "access_point_id": "door-1", "expires_at": "2027-01-01T00:00:00"},
        ).status_code
        == 422
    )


def test_rate_limit(client):
    for _ in range(8):
        client.post("/api/auth/login", json={"identifier": "nobody", "password": "wrong"})
    assert (
        client.post("/api/auth/login", json={"identifier": "nobody", "password": "wrong"}).status_code == 429
    )


def test_websocket_authenticated_events(client):
    with client.websocket_connect("/api/ws") as socket:
        client.post("/api/access-points/door-1/unlock")
        message = socket.receive_json()
        assert message["type"] in ("access_event", "telemetry")


def test_events_filters_csv_and_metrics(client):
    client.post("/api/access-points/door-1/unlock")
    assert client.get("/api/events?access_point_id=door-1&result=ACCESS_GRANTED").json()["total"] == 1
    csv = client.get("/api/events/export")
    assert csv.status_code == 200 and "encrypted" not in csv.text
    system = client.get("/api/system").json()
    assert system["process_ram_mb"] > 0
    assert system["queue_capacity"] == 4


def test_restart_preserves_configuration_and_fails_pending_session(tmp_path):
    config = Config(data_dir=tmp_path, mode="demo")
    app = create_app(config)
    with TestClient(app) as first:
        rt = app.state.runtime
        rt.store.execute("UPDATE cameras SET enabled=0 WHERE id='cam-01'")
        rt.store.insert(
            "verification_sessions",
            dict(
                id="pending",
                user_id="demo-1",
                camera_id="cam-01",
                access_point_id="door-1",
                state="VERIFYING",
                created_at="2026-12-07T00:00:00+00:00",
            ),
        )
        assert first.get("/health").status_code == 200
    with TestClient(create_app(config)) as second:
        rt = second.app.state.runtime
        assert rt.cameras.workers["cam-01"].status == "DISABLED"
        assert (
            rt.store.one("SELECT state FROM verification_sessions WHERE id='pending'")["state"]
            == "VERIFICATION_FAILED"
        )


def test_production_separate_database_and_no_demo_endpoints(tmp_path):
    config = Config(
        data_dir=tmp_path,
        mode="production",
        admin_password="Production-Admin-1234",
        detector=tmp_path / "missing-detector.onnx",
        recognizer=tmp_path / "missing-recognizer.onnx",
    )
    with TestClient(create_app(config), headers={"X-FacePass-Client": "console"}) as production:
        production.post("/api/auth/login", json={"identifier": "admin", "password": "Production-Admin-1234"})
        assert production.get("/api/cameras").json() == []
        assert production.post("/api/demo/cameras/cam-01/disconnect").status_code == 404
        assert production.post("/api/cameras", json={"name": "Fake"}).status_code == 422
        assert not production.get("/api/system").json()["vision_ready"]
