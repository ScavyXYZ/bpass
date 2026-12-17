import base64

from app.cameras.worker import CameraWorker


def test_preview_is_temporary(client, monkeypatch):
    rt = client.app.state.runtime
    before = set(rt.cameras.workers)
    original = CameraWorker.jpeg

    def one_frame(worker):
        image = original(worker)
        if image:
            worker.status = "ERROR"
            worker.stop_signal.set()
        return image

    monkeypatch.setattr(CameraWorker, "jpeg", one_frame)
    result = client.post("/api/cameras/preview", json={"name": "test", "source": "0"})
    assert result.is_success
    assert base64.b64decode(result.content).startswith(bytes.fromhex("ffd8"))
    assert rt.cameras.preview is None
    assert set(rt.cameras.workers) == before
    assert not rt.store.one("SELECT id FROM cameras WHERE name='test'")


def test_preview_guards(client):
    path = "/api/cameras/preview"
    for kind, source in [("file", "local"), ("usb", "[configured]"), ("http", "invalid")]:
        body = {"name": "test", "source_type": kind, "source": source}
        assert client.post(path, json=body).status_code == 422
    client.cookies.clear()
    assert client.post(path, json={"name": "test", "source": "1"}).status_code == 401
