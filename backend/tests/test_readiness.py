import time
from types import SimpleNamespace
from uuid import uuid4

from conftest import enrolled


def prepare(client):
    enrolled(client)
    assert client.put("/api/users/demo-1", json={"name": "Presenter", "face_pay": True}).is_success
    assert client.post(
        "/api/payments/credit/demo-1", json={"operation_id": str(uuid4()), "amount": 10000}
    ).is_success
    assert client.put(
        "/api/access-points/door-4", json={"name": "Door 4", "camera_ids": []}
    ).is_success
    assert client.put(
        "/api/cameras/cam-04", json={"name": "Checkout", "checkout": True}
    ).is_success
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if client.app.state.runtime.cameras.workers["cam-04"].buffer.latest():
            break
        time.sleep(0.02)


def check_map(response):
    assert response.status_code == 200, response.text
    return {row["id"]: row for row in response.json()["checks"]}


def test_empty_demo_reports_missing_checkout_and_participants(client):
    response = client.get("/api/system/readiness")
    checks = check_map(response)
    assert not response.json()["ready"]
    assert checks["cameras"]["ok"]
    assert not checks["checkout"]["ok"]
    assert not checks["enrollment"]["ok"]
    assert not checks["balance"]["ok"]
    assert not checks["led"]["required"]


def test_prepared_showcase_and_optional_controller(client):
    prepare(client)
    response = client.get("/api/system/readiness?expected_cameras=4")
    assert response.json()["ready"], response.json()
    assert response.json()["mode"] == "demo"
    assert "Симуляція" in check_map(response)["vision"]["detail"]
    required = client.get("/api/system/readiness?require_led=true")
    assert not required.json()["ready"]
    assert check_map(required)["led"]["required"]


def test_offline_camera_blocks_even_when_minimum_count_is_met(client):
    prepare(client)
    client.post("/api/demo/cameras/cam-01/disconnect")
    time.sleep(0.2)
    response = client.get("/api/system/readiness?expected_cameras=3")
    assert not response.json()["ready"]
    assert not check_map(response)["cameras"]["ok"]
    # The separate checkout is still available while an entrance is offline.
    assert check_map(response)["checkout"]["ok"]


def test_stale_video_is_not_reported_as_online(client, monkeypatch):
    prepare(client)
    worker = client.app.state.runtime.cameras.workers["cam-04"]
    monkeypatch.setattr(worker.buffer, "latest", lambda: SimpleNamespace(timestamp=time.monotonic() - 10))
    response = client.get("/api/system/readiness")
    assert not check_map(response)["checkout"]["ok"]


def test_permission_and_balance_must_be_usable_now(client):
    prepare(client)
    store = client.app.state.runtime.store
    store.execute("DELETE FROM permissions WHERE user_id='demo-1'")
    store.execute("UPDATE wallet_entries SET balance=0 WHERE user_id='demo-1'")
    checks = check_map(client.get("/api/system/readiness"))
    assert not checks["enrollment"]["ok"]
    assert not checks["balance"]["ok"]


def test_real_mode_never_uses_synthetic_camera_or_missing_models_as_ready(client, monkeypatch):
    rt = client.app.state.runtime
    monkeypatch.setattr(rt.config, "mode", "production")
    checks = check_map(client.get("/api/system/readiness"))
    assert not checks["vision"]["ok"]
    assert not checks["cameras"]["ok"]


def test_dead_background_task_blocks_readiness(client):
    dead_task = SimpleNamespace(done=lambda: True)
    rt = client.app.state.runtime
    rt.tasks.append(dead_task)
    try:
        assert not check_map(client.get("/api/system/readiness"))["tasks"]["ok"]
    finally:
        rt.tasks.remove(dead_task)


def test_readiness_is_authenticated_and_validates_count(client):
    assert client.get("/api/system/readiness?expected_cameras=0").status_code == 422
    assert client.get("/api/system/readiness?expected_cameras=65").status_code == 422
    assert client.post("/api/users", json={
        "name": "Viewer", "identifier": "viewer", "role_id": "viewer", "password": "Viewer-Password-123",
    }).is_success
    client.post("/api/auth/logout")
    assert client.get("/api/system/readiness").status_code == 401
    client.post("/api/auth/login", json={"identifier": "viewer", "password": "Viewer-Password-123"})
    assert client.get("/api/system/readiness").status_code == 403
