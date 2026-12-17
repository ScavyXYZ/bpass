import asyncio
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.config import Config
from app.hardware import led
from app.hardware.controller import MockController
from app.main import create_app


def test_led_shared_cameras_and_parallel_grants():
    hardware = MockController()
    points = ["a", "b", "c"]
    workers = [SimpleNamespace(config={"access_point_id": p}, status="ONLINE") for p in "aab"]
    assert led.encode_frame(points, hardware, workers) == b"BP1:RR--\n"
    asyncio.run(hardware.unlock("b", 3, "one"))
    assert led.encode_frame(points, hardware, workers) == b"BP1:RG--\n"
    asyncio.run(hardware.unlock("a", 3, "two"))
    workers[0].status = "OFFLINE"
    assert led.encode_frame(points, hardware, workers) == b"BP1:GG--\n"
    hardware.deadlines["a"] = 0
    workers[2].status = "OFFLINE"
    assert led.encode_frame(points, hardware, workers) == b"BP1:R---\n"


def test_denial_blanks_only_the_rejected_lane(monkeypatch):
    hardware = MockController()
    points = list("abcd")
    workers = [SimpleNamespace(config={"access_point_id": p}, status="ONLINE") for p in points]
    workers.append(SimpleNamespace(config={"access_point_id": None, "checkout": True, "id": "cash"}, status="ONLINE"))
    now = 10.0
    monkeypatch.setattr(led, "time", SimpleNamespace(monotonic=lambda: now))

    def frame():
        return led.encode_frame(points, hardware, workers, checkout_camera="cash", checkout_state="G")

    workers[1].last_denial_at = now
    for expected in [b"BP1:R-RRG\n", b"BP1:RRRRG\n"] * 4:
        assert frame() == expected
        now += 0.25
    assert frame() == b"BP1:RRRRG\n"
    workers[0].last_denial_at = workers[3].last_denial_at = now
    assert frame() == b"BP1:-RR-G\n"
    assert not hardware.commands
    asyncio.run(hardware.unlock("a", 3, "grant"))
    assert frame() == b"BP1:GRR-G\n"


def test_mapping_by_id_or_unique_name(client):
    store = client.app.state.runtime.store
    assert led.resolve_points(store, ["door-2", "Main entrance"], "demo") == ["door-2", "door-1"]
    for bad in (["door-1", "Main entrance"], ["absent"]):
        with pytest.raises(ValueError):
            led.resolve_points(store, bad, "demo")


def test_fifth_channel_and_offline_frames():
    hardware = MockController()
    points = list("abcde")
    workers = [SimpleNamespace(config={"access_point_id": p}, status="ONLINE") for p in points]
    assert led.encode_frame(points, hardware, workers) == b"BP1:RRRRR\n"
    asyncio.run(hardware.unlock("e", 3, "fifth"))
    assert led.encode_frame(points, hardware, workers) == b"BP1:RRRRG\n"
    workers[-1].status = "OFFLINE"
    assert led.encode_frame(points, hardware, workers) == b"BP1:RRRR-\n"
    with pytest.raises(ValueError):
        led.encode_frame(list("abcdef"), hardware, workers)


def test_five_channel_configuration_limit():
    assert len(Config(led_points=list("abcde"), _env_file=None).led_points) == 5
    with pytest.raises(ValueError):
        Config(led_points=list("abcdef"), _env_file=None)
    with pytest.raises(ValueError):
        Config(led_points=list("abcde"), led_checkout_camera="checkout", _env_file=None)


def test_checkout_channel_is_independent_of_door_state_and_expires(monkeypatch):
    hardware = MockController()
    points = list("abcd")
    workers = [SimpleNamespace(config={"access_point_id": p}, status="ONLINE") for p in points]
    cashier = SimpleNamespace(
        config={"id": "cashier", "access_point_id": None, "checkout": True}, status="ONLINE"
    )
    workers.append(cashier)
    display = led.LedDisplay("fake", points, checkout_camera="cashier")

    def frame():
        return led.encode_frame(points, hardware, workers, checkout_camera="cashier",
                                checkout_state=display.checkout_state())

    now = 10.0
    monkeypatch.setattr(led, "time", SimpleNamespace(monotonic=lambda: now))
    red, dark, green = b"BP1:RRRRR\n", b"BP1:RRRR-\n", b"BP1:RRRRG\n"
    assert frame() == red
    display.payment_result("another-camera", True)
    assert frame() == red
    display.payment_result("cashier", True)
    assert frame() == green
    now += 2.99
    assert frame() == green
    now = 13.0
    assert frame() == red
    display.payment_result("cashier", False)
    for expected in [dark, red] * 4:
        assert frame() == expected
        now += 0.25
    assert frame() == red
    now += 0.5
    assert frame() == red
    display.payment_result("cashier", True)
    display.payment_started("cashier")
    assert frame() == red
    display.payment_result("cashier", True)
    cashier.status = "OFFLINE"
    assert frame() == b"BP1:RRRR-\n"
    assert not hardware.commands


def wait_for(predicate):
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("Timed out waiting for LED update")


def test_led_usb_disconnect_and_reconnect(tmp_path, monkeypatch):
    from conftest import completed, enrolled

    frames = []

    class Board:
        hello = False
        disconnect = False
        opens = 0

        def __init__(self, port, speed, **kwargs):
            assert (port, speed) == ("fake", 115200)
            Board.opens += 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read_until(self, *args, **kwargs):
            if Board.disconnect:
                Board.disconnect = False
                raise OSError("USB unplugged")
            return b"BPASS-LED/1\r\n" if Board.hello else b"boot log\n"

        def write(self, frame):
            frames.append(frame)

    monkeypatch.setattr(led.serial, "Serial", Board)
    config = Config(
        mode="demo",
        data_dir=tmp_path,
        detector=tmp_path / "none",
        led_port="fake",
        led_points=["door-1", "door-2"],
    )
    with TestClient(create_app(config), headers={"X-FacePass-Client": "console"}) as client:
        assert client.post(
            "/api/auth/login", json={"identifier": "admin", "password": "FacePass-Demo-2026!"}
        ).is_success
        wait_for(lambda: Board.opens == 1)
        assert not frames
        Board.hello = True
        wait_for(lambda: b"BP1:RR--\n" in frames)
        assert client.get("/api/system").json()["led_display"]["connected"]
        enrolled(client)
        body = {"identifier": "FP-1001", "camera_id": "cam-01"}
        session = client.post("/api/verification", json=body).json()["id"]
        assert completed(client, session)["state"] == "ACCESS_GRANTED"
        wait_for(lambda: b"BP1:GR--\n" in frames)
        Board.disconnect = True
        wait_for(lambda: not client.app.state.runtime.led.connected)
        frames.clear()
        client.app.state.runtime.hardware.mock.deadlines.clear()
        wait_for(lambda: Board.opens == 2 and b"BP1:RR--\n" in frames)
        assert b"BP1:GR--\n" not in frames
    assert frames[-1] == b"BP1:----\n"


def test_auto_port_tracks_ch340_and_rejects_ambiguous_devices(monkeypatch):
    adapter = SimpleNamespace(vid=0x1A86, pid=0x7523, device="COM8")
    ports = [adapter]
    monkeypatch.setattr(led.list_ports, "comports", lambda: ports)
    assert led.find_board_port() == "COM8"
    adapter.device = "COM9"
    assert led.find_board_port() == "COM9"
    ports.append(SimpleNamespace(vid=0x1A86, pid=0x7523, device="COM10"))
    with pytest.raises(OSError):
        led.find_board_port()


def test_auto_layout_follows_checkout_and_terminals(client):
    rt = client.app.state.runtime
    rt.auto_led_layout = True
    rt.led = led.LedDisplay("auto", [])
    rt.sync_lanes()
    assert rt.led.points == ["door-1", "door-2", "door-3", "door-4"]
    assert rt.led.checkout_camera is None
    cam = client.post("/api/cameras", json={"name": "POS", "checkout": True}).json()["id"]
    assert rt.led.checkout_camera == cam
    rt.led.payment_result(cam, True)
    assert client.delete("/api/cameras/" + cam).is_success
    assert rt.led.checkout_camera is None
    assert rt.led.payment_until == 0
