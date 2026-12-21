import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from conftest import completed
from app.api.payments import Charge, record


def operation(amount=1250, **fields):
    return dict(operation_id=str(uuid4()), amount=amount, **fields)


def setup_checkout(client):
    r = client.post(
        "/api/cameras", json={"name": "Desk", "source_type": "synthetic", "source": "8", "checkout": True}
    )
    assert r.status_code == 201, r.text
    camera = r.json()["id"]
    member = client.post(
        "/api/users", json={"name": "Buyer", "identifier": "new-buyer", "face_pay": True}
    ).json()["id"]
    for _ in range(80):
        if client.app.state.runtime.cameras.workers[camera].status == "ONLINE":
            break
        time.sleep(0.03)
    session = client.post("/api/enrollment", json={"user_id": member, "camera_id": camera, "consent": True})
    assert session.is_success, session.text
    assert completed(client, session.json()["id"])["state"] == "STANDBY"
    return camera, member


def test_checkout_led_tracks_committed_payment_and_not_receipt_retries(client):
    from app.hardware.led import LedDisplay

    cam, user = setup_checkout(client)
    rt = client.app.state.runtime
    rt.led = LedDisplay("unused", [], checkout_camera=cam)
    assert client.post("/api/payments/credit/" + user, json=operation(1250)).is_success
    payment = operation(camera_id=cam, demo_user=user)
    assert client.post("/api/payments/charge", json=payment).json()["kind"] == "paid"
    assert rt.led.checkout_state() == "G"
    board = client.get("/api/system/board").json()
    assert board["slots"][4]["light"] == "G"
    assert board["events"][0]["result"] == "paid"
    assert "balance" not in board["events"][0]
    deadline = rt.led.payment_until
    assert client.post("/api/payments/charge", json=payment).json()["kind"] == "paid"
    assert rt.led.payment_until == deadline
    rt.led.payment_until -= 4
    assert client.post("/api/payments/charge", json=payment).is_success
    assert rt.led.checkout_state() == "R"  # Historical receipts do not replay green.
    assert client.post("/api/payments/charge", json=operation(1, camera_id=cam, demo_user=user)).json()["kind"] == "insufficient"
    assert rt.led.payment_state == "R"
    board = client.get("/api/system/board").json()
    assert board["slots"][4]["light"] == "blink"
    assert [ev["result"] for ev in board["events"]] == ["insufficient", "paid"]
    assert not rt.hardware.mock.commands


def test_checkout_led_clears_previous_success_and_marks_failed_identification(client, monkeypatch):
    from fastapi import HTTPException
    from app.hardware.led import LedDisplay

    cam, user = setup_checkout(client)
    rt = client.app.state.runtime
    rt.led = LedDisplay("unused", [], checkout_camera=cam)
    rt.led.payment_result(cam, True)

    async def failure(*args):
        assert rt.led.checkout_state() == "R"
        raise HTTPException(409, "Not recognized")

    monkeypatch.setattr("app.api.payments.identify", failure)
    assert client.post("/api/payments/charge", json=operation(camera_id=cam, demo_user=user)).status_code == 409
    assert rt.led.payment_state == "R"
    assert not rt.store.all("SELECT * FROM wallet_entries")
    assert not rt.hardware.mock.commands


def test_checkout_and_insufficient_funds(client):
    cam, user = setup_checkout(client)
    credit = operation(1250)
    for _ in range(2):
        assert client.post("/api/payments/credit/" + user, json=credit).json()["balance"] == 1250
    request = operation(camera_id=cam, demo_user=user)
    for _ in range(2):
        result = client.post("/api/payments/charge", json=request)
        assert result.is_success, result.text
        assert result.json()["kind"] == "paid" and result.json()["balance"] == 0
    assert client.post("/api/payments/charge", json={**request, "amount": 100}).status_code == 409
    result = client.post("/api/payments/charge", json=operation(1, camera_id=cam, demo_user=user))
    assert result.json()["kind"] == "insufficient" and result.json()["balance"] == 0
    assert [e["kind"] for e in client.get("/api/payments").json()] == ["insufficient", "paid", "credit"]
    assert not client.app.state.runtime.hardware.mock.commands
    assert client.get("/api/passages").json()["items"] == []
    assert client.delete("/api/users/" + user).is_success
    assert all(e["name"] is None for e in client.get("/api/payments").json())


def test_checkout_limits_and_consent(client):
    for value in [0, -1, 1.1, True, "10", 100_000_000]:
        assert client.post("/api/payments/credit/demo-1", json=operation(value)).status_code == 422
    assert (
        client.post(
            "/api/payments/charge", json=operation(camera_id="cam-01", demo_user="demo-1")
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/cameras", json={"checkout": True, "name": "Bad", "access_point_id": "door-1"}
        ).status_code
        == 422
    )
    cam, user = setup_checkout(client)
    assert client.delete("/api/enrollment/" + user).is_success
    assert (
        client.post("/api/payments/charge", json=operation(camera_id=cam, demo_user=user)).status_code == 409
    )
    assert client.get("/api/payments").json() == []


def test_concurrent_charge_never_overdraws(client):
    cam, user = setup_checkout(client)
    actor = client.get("/api/auth/me").json()["id"]
    store = client.app.state.runtime.store
    assert client.post("/api/payments/credit/" + user, json=operation(1500)).is_success
    revision = store.one("SELECT revision FROM gallery_version")["revision"]

    def purchase(_):
        return record(store, Charge(**operation(camera_id=cam)), actor, user, revision=revision)["kind"]

    with ThreadPoolExecutor(max_workers=4) as executor:
        assert sorted(executor.map(purchase, range(4))) == ["insufficient"] * 3 + ["paid"]
    assert client.get("/api/payments").json()[0]["balance"] == 250


@pytest.mark.parametrize("classic", [False, True])
def test_production_face_search_without_claimed_user(client, monkeypatch, classic):
    """Feed controlled observations through the production 128-dimensional gallery."""
    from types import SimpleNamespace

    import numpy as np
    from app.verification.gallery import Gallery
    from app.vision.engine import Observation

    camera, member = setup_checkout(client)
    rt = client.app.state.runtime
    monkeypatch.setattr(rt.config, "classic_checks", classic)
    vector = np.eye(1, 128, dtype=np.float32)[0]
    rt.store.execute(
        "UPDATE biometric_templates SET encrypted=?,model='fixture' WHERE user_id=?",
        (rt.vault.encrypt(vector.tobytes()), member),
    )
    assert client.post("/api/payments/credit/" + member, json=operation(500)).is_success
    monkeypatch.setattr(rt.config, "mode", "production")
    original = rt.cameras.workers[camera]
    stub = SimpleNamespace(
        config={**original.config, "source_type": "usb"},
        status="ONLINE",
        buffer=original.buffer,
        stop=original.stop,
        snapshot=original.snapshot,
    )
    monkeypatch.setitem(rt.cameras.workers, camera, stub)
    observations = []

    def observe(image):
        observations.append(1)
        frame_vector = vector.copy()
        frame_vector[1] += len(observations) * 0.0001
        return Observation("VERIFYING", "test", frame_vector, liveness="LIVE", liveness_score=0.92 if classic else 0.999, pose=0.0)

    model = SimpleNamespace(
        model_id="fixture",
        ready=True,
        observe=observe,
        liveness=SimpleNamespace(status=lambda: {"available": True}),
    )
    monkeypatch.setattr(rt, "vision", model)
    monkeypatch.setattr(rt.verification, "engine", model)
    monkeypatch.setattr(rt, "payment_gallery", Gallery(rt.verification, payments=True))
    url = "/api/payments/charge"
    assert client.post(url, json=operation(250, camera_id=camera, demo_user=member)).status_code == 422
    assert client.post(url, json=operation(250, camera_id=camera, user_id=member)).status_code == 422
    receipt = client.post(url, json=operation(250, camera_id=camera)).json()
    assert receipt["user_id"] == member and receipt["balance"] == 250
    assert len(observations) == rt.config.passive_frames
    model.observe = lambda image: Observation("VERIFYING", "test", vector, liveness="SPOOF")
    assert client.post(url, json=operation(100, camera_id=camera)).status_code == 409
    assert client.get("/api/payments").json()[0]["balance"] == 250
