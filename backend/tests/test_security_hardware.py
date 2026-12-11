import asyncio
import hashlib
import hmac
import json
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.config import Config
from app.hardware.serial_controller import SerialController
from app.main import create_app
from conftest import completed, enrolled


def test_rtsp_source_encrypted_and_edit_retains_secret(client):
    result = client.post(
        "/api/cameras",
        json={
            "name": "Secure source",
            "source_type": "rtsp",
            "source": "rtsp://person:secret@127.0.0.1:1/live",
            "enabled": False,
        },
    )
    assert result.status_code == 201
    camera_id = result.json()["id"]
    stored = client.app.state.runtime.store.one("SELECT source FROM cameras WHERE id=?", (camera_id,))
    assert stored["source"].startswith("enc:") and "secret" not in stored["source"]
    assert (
        client.put(
            f"/api/cameras/{camera_id}",
            json={"name": "Updated", "source_type": "rtsp", "source": "[configured]", "enabled": False},
        ).status_code
        == 200
    )
    assert (
        client.app.state.runtime.cameras.workers[camera_id].config["source"]
        == "rtsp://person:secret@127.0.0.1:1/live"
    )


def test_demo_cannot_control_physical_actuator(client):
    result = client.put("/api/hardware/door-1", json={"kind": "serial", "port": "COM9", "key": "k" * 32})
    assert result.status_code == 409
    assert client.app.state.runtime.hardware.snapshot("door-1")["simulated"]


def test_revoked_permission_before_face_decision_denies(client):
    enrolled(client)
    client.delete("/api/permissions/permission-1")
    session = client.post("/api/verification", json={"identifier": "FP-1001", "camera_id": "cam-01"}).json()
    assert completed(client, session["id"])["state"] == "ACCESS_DENIED"


def test_unknown_pad_denies_even_perfect_match(client):
    enrolled(client)
    rt = client.app.state.runtime
    # Feed the controlled UNKNOWN observation through the normal single-owner scheduler.
    session = client.post(
        "/api/verification", json={"identifier": "FP-1001", "camera_id": "cam-01", "demo_result": "uncertain"}
    ).json()
    evidence = completed(client, session["id"])
    assert evidence["state"] == "VERIFICATION_FAILED"
    assert evidence["face_match"] == 1
    assert evidence["similarity"] == pytest.approx(1, abs=1e-6)
    assert evidence["liveness"] == "UNKNOWN"
    assert rt.hardware.snapshot("door-1")["state"] == "LOCKED"


def test_serial_authenticated_ack_and_tamper_rejection(monkeypatch):
    key = b"a" * 32

    class FakeSerial:
        corrupt = False

        def __init__(self, *args, **kwargs):
            self.payload = ""

        def write(self, message):
            self.payload = json.loads(message)["payload"]

        def read_until(self, *args):
            parts = self.payload.split("|")
            reply = dict(
                ok=True,
                id=parts[1] if parts[0] == "HELLO" else parts[3],
                boot="boot-nonce",
                sequence=0 if parts[0] == "HELLO" else int(parts[2]),
                state="LOCKED",
                sensor="CLOSED",
            )
            payload = json.dumps(reply)
            signature = hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()
            return json.dumps(dict(payload=payload, mac="0" * 64 if self.corrupt else signature)).encode()

        def close(self):
            pass

    monkeypatch.setitem(sys.modules, "serial", SimpleNamespace(Serial=FakeSerial))

    async def run():
        controller = SerialController("test", key)
        await controller.heartbeat()
        await controller.unlock("door", 3, "command-id")
        assert controller.sequence == 1
        assert controller.snapshot("door")["connected"]
        controller.serial.corrupt = True
        with pytest.raises(RuntimeError, match="authentication"):
            await controller.heartbeat()
        await controller.close()

    asyncio.run(run())


def test_missing_esp32_does_not_block_backend(tmp_path):
    app = create_app(Config(data_dir=tmp_path, mode="production", admin_password="Production-Admin-1234"))
    with TestClient(app, headers={"X-FacePass-Client": "console"}) as client:
        client.post("/api/auth/login", json={"identifier": "admin", "password": "Production-Admin-1234"})
        point = client.post("/api/access-points", json={"name": "Physical test door"}).json()
        result = client.put(
            "/api/hardware/" + point["id"], json={"kind": "serial", "port": "COM9999", "key": "k" * 32}
        )
        assert result.status_code == 200 and not result.json()["connected"]
        assert client.post("/api/access-points/" + point["id"] + "/unlock").status_code == 503
        assert client.get("/health").status_code == 200


def test_expired_session_and_origin_defense(client):
    client.app.state.runtime.store.execute("UPDATE auth_sessions SET expires_at='2000-01-01T00:00:00+00:00'")
    assert client.get("/api/system").status_code == 401
    assert (
        client.post(
            "/api/auth/login",
            headers={"Origin": "https://untrusted.example"},
            json={"identifier": "admin", "password": "FacePass-Demo-2026!"},
        ).status_code
        == 403
    )


def test_console_assets_and_openapi_are_served(client):
    assert client.get("/").status_code == 200
    assert client.get("/console/").status_code == 200
    assert client.get("/console/app.js").status_code == 200
    spec = client.get("/openapi.json").json()
    assert "/api/hardware/{point_id}" in spec["paths"]
