import time

import pytest
from fastapi.testclient import TestClient

from app.api.routes import limiter
from app.core.config import Config
from app.main import create_app


@pytest.fixture
def client(tmp_path):
    limiter.buckets.clear()
    app = create_app(
        Config(
            data_dir=tmp_path,
            mode="demo",
            detector=tmp_path / "missing-detector.onnx",
            recognizer=tmp_path / "missing-recognizer.onnx",
        )
    )
    with TestClient(app, headers={"X-FacePass-Client": "console"}) as client:
        response = client.post(
            "/api/auth/login", json={"identifier": "admin", "password": "FacePass-Demo-2026!"}
        )
        assert response.status_code == 200
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if all(w.status == "ONLINE" for w in app.state.runtime.cameras.workers.values()):
                break
            time.sleep(0.02)
        yield client


def completed(client, session_id):
    for _ in range(100):
        row = client.get(f"/api/verification/{session_id}").json()
        if row["finished_at"]:
            return row
        time.sleep(0.03)
    raise AssertionError("Session did not finish")


def enrolled(client):
    result = client.post(
        "/api/enrollment", json={"user_id": "demo-1", "camera_id": "cam-01", "consent": True}
    )
    assert result.status_code == 201, result.text
    assert completed(client, result.json()["id"])["state"] == "STANDBY"
