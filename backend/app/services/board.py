"""Read-only projection of four access lanes, one checkout and recent decisions."""
import time
from datetime import datetime

from app.hardware.led import FAILED_SECONDS, encode_frame


def board_snapshot(rt):
    now = time.monotonic()
    points = rt.store.all(
        "SELECT id,name FROM access_points WHERE enabled=1 AND deleted_at IS NULL ORDER BY rowid"
    )
    cameras = rt.store.all(
        "SELECT id,name,access_point_id,checkout FROM cameras WHERE enabled=1 ORDER BY rowid"
    )
    workers = rt.cameras.workers
    led = rt.led
    channels = list(led.points[:4]) if led else []
    names = {p["id"]: p["name"] for p in points}
    assigned = {c["access_point_id"] for c in cameras if not c["checkout"]}
    remaining = sorted((p for p in names if p not in channels), key=lambda p: p not in assigned)
    order = (channels + remaining)[:4]
    checkout = (led.checkout_camera if led else None) or next(
        (c["id"] for c in cameras if c["checkout"]), None
    )

    def fresh(camera):
        w = workers.get(camera["id"])
        frame = w.buffer.latest() if w and w.status == "ONLINE" else None
        return frame is not None and now - frame.timestamp < 1

    events = rt.store.all(
        """SELECT e.created_at,e.result,e.access_point_id AS point,e.camera_id,
        coalesce(p.terminal,a.name) AS station,p.direction,
        CASE WHEN e.result='ACCESS_GRANTED' THEN u.name END AS person
        FROM access_events e LEFT JOIN access_points a ON a.id=e.access_point_id
        LEFT JOIN passages p ON p.event_id=e.id LEFT JOIN users u ON u.id=e.user_id
        WHERE e.access_point_id IS NOT NULL ORDER BY e.rowid DESC LIMIT 12"""
    )
    events += rt.store.all(
        """SELECT w.created_at,w.kind AS result,w.camera_id,w.station,w.amount,
        CASE WHEN w.kind='paid' THEN u.name END AS person
        FROM wallet_entries w LEFT JOIN users u ON u.id=w.user_id
        WHERE w.kind IN ('paid','insufficient') ORDER BY w.seq DESC LIMIT 12"""
    )
    for extra in rt.verification.board_alerts:
        station = next((c["name"] for c in cameras if c["id"] == extra["camera_id"]), None)
        if station:
            events.append({**extra, "station": names.get(extra.get("point"), station)})
    events.sort(key=lambda row: row["created_at"], reverse=True)
    for event in events:
        # Project only the first name, never balances, identifiers or snapshots.
        event["person"] = (event.get("person") or "").strip().partition(" ")[0]
    wall = time.time()

    def recent(event):
        return wall - datetime.fromisoformat(event["created_at"]).timestamp() < 4

    slots = []
    lights = ""
    if led:
        lights = encode_frame(
            led.points, rt.hardware, workers.values(), checkout_camera=led.checkout_camera,
            checkout_state=led.checkout_state(),
        ).decode().strip()[4:]
    for i in range(5):
        cash = i == 4
        point = order[i] if i < len(order) else None
        choices = [c for c in cameras if (
            c["id"] == checkout and c["checkout"] if cash
            else point and c["access_point_id"] == point and not c["checkout"]
        )]
        cam = next((c for c in choices if fresh(c)), choices[0] if choices else None)
        cid = cam["id"] if cam else None
        online = bool(cam and fresh(cam))
        state = "UNASSIGNED" if not cam else "OFFLINE"
        last = next((e for e in events if (
            cid and e["camera_id"] == cid and not e.get("point") if cash
            else point and e.get("point") == point
        )), None)
        if online:
            w = workers[cid]
            gate = rt.gates.get(cid)
            if cash:
                state = "PAYING" if cid in rt.payment_cameras else "REGISTER"
            elif rt.config.mode == "demo" or cid in rt.verification.active:
                state = w.verification_state
                if state in ("STANDBY", "WAITING_FOR_IDENTIFIER", "ACCESS_GRANTED", "ACCESS_DENIED"):
                    state = "TURNSTILE_READY"
            elif gate and gate.worker is w and now - gate.display_at < 1:
                state = gate.display
            else:
                state = "TURNSTILE_PAUSED"
            if last and recent(last) and state != "PAYING":
                state = last["result"]
        mapped = led and (cash and led.checkout_camera == cid or not cash and i < len(channels))
        light = lights[i] if mapped and i < len(lights) else "-"
        if not online:
            light = "-"
        if mapped and online and light != "G":
            if cash and led.payment_until > now and led.payment_state == "R":
                light = "blink"
            elif not cash and any(
                now - (getattr(workers.get(c["id"]), "last_denial_at", None) or -FAILED_SECONDS)
                < FAILED_SECONDS for c in choices if fresh(c)
            ):
                light = "blink"
        slots.append(dict(
            name="Каса" if cash else names.get(point, f"Термінал {i + 1}"),
            camera=cam["name"] if cam else None, id=cid, online=online, state=state,
            light=light, last=last if last and recent(last) and state == last["result"] else None,
        ))
    if led and led.skip_second:
        slots.pop(3)
    return dict(slots=slots, events=events[:10], connected=bool(led and led.connected),
                configured=bool(led), demo=rt.config.mode == "demo")
