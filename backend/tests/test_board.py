import time
from types import SimpleNamespace

from app.hardware.led import LedDisplay


def test_board_freshness_led_mapping_and_auth(client, monkeypatch):
    rt = client.app.state.runtime
    rt.led = LedDisplay("unused", ["door-2", "door-1"])
    path = "/api/system/board"
    response = client.get(path)
    assert response.headers["cache-control"] == "no-store"
    board = response.json()
    assert not board["connected"] and board["configured"]
    slots = board["slots"]
    assert len(slots) == 5
    assert slots[0]["id"] == "cam-02" and slots[1]["id"] == "cam-01"
    assert slots[0]["light"] == "R"
    assert slots[4]["id"] is None and slots[4]["state"] == "UNASSIGNED"
    worker = rt.cameras.workers["cam-02"]
    worker.last_denial_at = time.monotonic()
    assert client.get(path).json()["slots"][0]["light"] == "blink"
    monkeypatch.setattr(worker.buffer, "latest", lambda: SimpleNamespace(timestamp=time.monotonic() - 3))
    slot = client.get(path).json()["slots"][0]
    assert slot["state"] == "OFFLINE" and slot["light"] == "-" and not slot["online"]
    client.cookies.clear()
    assert client.get(path).status_code == 401


def test_disabled_led_pair_skips_only_second_physical_channel():
    from app.hardware.led import skip_second_pair

    assert skip_second_pair(b"BP1:GRG-\n") == b"BP1:G-RG\n"
    assert skip_second_pair(b"BP1:RG-RG\n") == b"BP1:R-G-G\n"
    assert skip_second_pair(b"TEST:ALL\n") == b"TEST:ALL\n"
