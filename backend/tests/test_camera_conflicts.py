from fastapi.testclient import TestClient

from app.cameras.worker import CameraWorker
from app.core.config import Config
from app.main import create_app


def test_duplicate_device_does_not_start_twice_or_overwrite_existing_config(client, monkeypatch):
    starts = []
    monkeypatch.setattr(
        CameraWorker, "start", lambda w: starts.append(w.config["id"]) if w.config["enabled"] else None
    )
    data = {"name": "Iriun", "source": "0", "source_type": "usb", "access_point_id": "door-1"}
    original = client.post("/api/cameras", json=data).json()["id"]
    duplicate = {**data, "name": "Copy", "source": "00", "source_type": "virtual"}
    response = client.post("/api/cameras", json=duplicate)
    assert response.status_code == 409 and "Iriun" in response.json()["detail"]
    second = client.post("/api/cameras", json={**duplicate, "enabled": False}).json()["id"]
    assert client.post(f"/api/cameras/{second}/start").status_code == 409
    assert (
        client.put(f"/api/cameras/{second}", json={**duplicate, "source": "[configured]"}).status_code == 409
    )
    assert starts == [original]
    assert client.post(f"/api/cameras/{original}/stop").is_success
    assert client.post(f"/api/cameras/{second}/start").is_success
    assert starts == [original, second]


def test_restart_prefers_assigned_usb_over_orphan(tmp_path, monkeypatch):
    cfg = Config(data_dir=tmp_path, mode="demo", detector=tmp_path / "none", led_port=None)
    starts = []
    monkeypatch.setattr(CameraWorker, "start", lambda w: starts.append(w.config["id"]))
    with TestClient(create_app(cfg)) as first:
        db = first.app.state.runtime.store
        db.execute("UPDATE cameras SET source_type='usb',source='0' WHERE id IN ('cam-01','cam-02')")
        db.execute("UPDATE cameras SET access_point_id=NULL WHERE id='cam-01'")
    starts.clear()
    with TestClient(create_app(cfg)) as second:
        rt = second.app.state.runtime
        assert "cam-01" not in starts and "cam-02" in starts
        assert rt.cameras.workers["cam-01"].status == "CONFLICT"
        assert rt.store.one("SELECT count(*) AS n FROM cameras")["n"] == 4
        assert second.get("/health").is_success
