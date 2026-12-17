import pytest
from starlette.websockets import WebSocketDisconnect


def test_live_tile(client):
    with client.websocket_connect("/api/cameras/cam-01/live") as ws:
        first = ws.receive_bytes()
        assert first.startswith(bytes.fromhex("ffd8"))
        ws.send_text("next")
        assert ws.receive_bytes().startswith(bytes.fromhex("ffd8"))
        ws.send_text("stop")
        with pytest.raises(WebSocketDisconnect):
            ws.receive_bytes()


def test_live_tile_rejects_cross_origin_and_anonymous(client):
    path = "/api/cameras/cam-01/live"
    with pytest.raises(WebSocketDisconnect) as denied:
        with client.websocket_connect(path, headers={"origin": "https://example.org"}):
            pass
    assert denied.value.code == 4403
    client.cookies.clear()
    with pytest.raises(WebSocketDisconnect) as anonymous:
        with client.websocket_connect(path):
            pass
    assert anonymous.value.code == 4401
