import asyncio
import base64
import csv
import io
import json
import secrets
import sys
import time
from urllib.parse import quote
from datetime import datetime, timedelta, timezone
from typing import Literal

import anyio
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.auth import RateLimiter, administrator, authenticated, operator, runtime, user_from_token
from app.api.payments import router as payment_router
from app.api.schemas import (
    CameraInput,
    EnrollmentInput,
    LoginInput,
    PermissionInput,
    PointInput,
    ScheduleInput,
    SettingsInput,
    UserInput,
    VerifyInput,
)
from app.cameras.worker import CameraWorker
from app.core.security import password_hash, password_matches, token_digest
from app.database.store import uid, utcnow
from app.services.runtime import Runtime
from app.services.board import board_snapshot
from app.services.readiness import showcase_readiness

router = APIRouter(prefix="/api")
router.include_router(payment_router)
limiter = RateLimiter()


def require_row(rt: Runtime, table: str, key: str) -> dict:
    row = rt.store.one(f"SELECT * FROM {table} WHERE id=?", (key,))
    if not row or (table == "access_points" and row["deleted_at"] is not None):
        raise HTTPException(404, f"{table} record not found")
    return row


@router.post("/auth/login")
def login(body: LoginInput, request: Request, response: Response, rt: Runtime = Depends(runtime)) -> dict:
    limiter.check("login-ip:" + request.client.host, 20)
    limiter.check("login-user:" + body.identifier, 8)
    user = rt.store.one("SELECT * FROM users WHERE identifier=? AND active=1", (body.identifier,))
    if (
        not user
        or not user["password_hash"]
        or not password_matches(body.password, user["password_hash"])
        or user["role_id"] == "member"
    ):
        rt.store.audit("login_failed", "Invalid administrator/operator credentials")
        raise HTTPException(401, "Invalid credentials")
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(minutes=rt.config.session_minutes)).isoformat()
    rt.store.insert(
        "auth_sessions", dict(token_hash=token_digest(token), user_id=user["id"], expires_at=expires)
    )
    response.set_cookie(
        "facepass_session",
        token,
        httponly=True,
        secure=rt.config.secure_cookie,
        samesite="strict",
        max_age=rt.config.session_minutes * 60,
    )
    rt.store.audit("login", "Console login", user["id"])
    return dict(id=user["id"], name=user["name"], role_id=user["role_id"])


@router.get("/auth/me")
def me(user: dict = Depends(authenticated)) -> dict:
    return {key: user[key] for key in ("id", "name", "role_id")}


@router.post("/auth/logout")
def logout(
    request: Request, response: Response, rt: Runtime = Depends(runtime), user: dict = Depends(authenticated)
) -> dict:
    rt.store.execute(
        "DELETE FROM auth_sessions WHERE token_hash=?", (token_digest(request.cookies["facepass_session"]),)
    )
    response.delete_cookie("facepass_session")
    return {"ok": True}


@router.get("/cameras", dependencies=[Depends(authenticated)])
def cameras(rt: Runtime = Depends(runtime)) -> list[dict]:
    return rt.cameras.snapshots()


@router.get("/cameras/devices", dependencies=[Depends(administrator)])
def camera_devices() -> list[dict]:
    """List local capture devices using the same backend as the camera worker."""
    if sys.platform != "win32":
        return []
    import cv2
    from cv2_enumerate_cameras import enumerate_cameras

    devices = []
    for device in enumerate_cameras(cv2.CAP_DSHOW):
        name = device.name or "Камера"
        if "iriun" in name.casefold():
            name = "Віртуальна камера"
        devices.append({"index": device.index, "name": name})
    return devices


def check_usb(rt, values):
    conflict = rt.cameras.conflict(values)
    if conflict:
        raise HTTPException(409, conflict)


@router.post("/cameras/preview", dependencies=[Depends(administrator)])
async def preview_camera(body: CameraInput, request: Request, rt: Runtime = Depends(runtime)):
    if body.source == "[configured]" or body.source_type == "file":
        raise HTTPException(422, "Unsupported preview source")
    if body.source_type == "synthetic" and rt.config.mode != "demo":
        raise HTTPException(422, "Synthetic cameras are restricted to demo mode")
    values = body.model_dump()
    values.update(id="preview", enabled=True, checkout=False, access_point_id=None)
    manager = rt.cameras
    check_usb(rt, values)
    token = request.cookies.get("facepass_session")

    async def frames():
        # A temporary capture never enters the database, recognition or payment lanes.
        worker = CameraWorker(values)
        try:
            async with manager.lock:
                if manager.conflict(values):
                    return
                await manager.stop_preview()
                manager.preview = worker
                worker.start()
            deadline = time.monotonic() + 10
            last_sequence = -1
            while manager.preview is worker and time.monotonic() < deadline:
                if worker.status == "ERROR" or await request.is_disconnected():
                    break
                user = user_from_token(rt, token)
                if not user or user["role_id"] != "admin":
                    break
                frame = worker.buffer.latest()
                if frame and frame.sequence != last_sequence:
                    image = await asyncio.to_thread(worker.jpeg)
                    if image:
                        last_sequence = frame.sequence
                        deadline = time.monotonic() + 5
                        yield base64.b64encode(image) + b"\n"
                await asyncio.sleep(0.15)
        finally:
            with anyio.CancelScope(shield=True):
                async with manager.lock:
                    await manager.stop_preview(worker)

    return StreamingResponse(frames(), media_type="text/plain", headers={"X-Accel-Buffering": "no"})


@router.post("/cameras", dependencies=[Depends(administrator)], status_code=201)
async def add_camera(body: CameraInput, rt: Runtime = Depends(runtime)) -> dict:
    if body.source == "[configured]":
        raise HTTPException(422, "A new camera requires a source address")
    if len(rt.cameras.workers) >= rt.config.max_cameras:
        raise HTTPException(409, "Camera capacity reached")
    values = body.model_dump()
    if values["access_point_id"]:
        require_row(rt, "access_points", values["access_point_id"])
    if rt.config.mode == "production" and body.source_type == "synthetic":
        raise HTTPException(422, "Synthetic cameras are restricted to demo mode")
    values["id"] = uid()
    check_usb(rt, values)
    values["source"] = "enc:" + rt.vault.encrypt(values["source"].encode()).decode()
    rt.store.insert("cameras", values)
    await rt.cameras.replace(values)
    rt.sync_lanes()
    rt.store.audit("camera_added", values["id"])
    return {**values, "source": "[configured]"}


@router.put("/cameras/{camera_id}", dependencies=[Depends(administrator)])
async def edit_camera(camera_id: str, body: CameraInput, rt: Runtime = Depends(runtime)) -> dict:
    old = require_row(rt, "cameras", camera_id)
    values = body.model_dump()
    if "access_point_id" not in body.model_fields_set:
        values["access_point_id"] = old["access_point_id"]
        if values["access_point_id"] and body.checkout:
            raise HTTPException(409, "Спочатку від’єднайте камеру в налаштуваннях термінала.")
    if body.source == "[configured]":
        if body.source_type != old["source_type"]:
            raise HTTPException(422, "Changing source type requires a new address")
        values["source"] = old["source"]
    else:
        values["source"] = "enc:" + rt.vault.encrypt(values["source"].encode()).decode()
    if values["access_point_id"]:
        require_row(rt, "access_points", values["access_point_id"])
    if rt.config.mode == "production" and body.source_type == "synthetic":
        raise HTTPException(422, "Synthetic cameras are restricted to demo mode")
    check_usb(rt, {**values, "id": camera_id})
    await rt.verification.cancel_camera(camera_id, "Camera configuration changed")
    rt.store.execute(
        f"UPDATE cameras SET {','.join(key + '=?' for key in values)} WHERE id=?",
        (*values.values(), camera_id),
    )
    await rt.cameras.replace({**values, "id": camera_id})
    rt.sync_lanes()
    rt.store.audit("camera_edited", camera_id)
    return {"ok": True}


@router.delete("/cameras/{camera_id}", dependencies=[Depends(administrator)])
async def delete_camera(camera_id: str, rt: Runtime = Depends(runtime)) -> dict:
    require_row(rt, "cameras", camera_id)
    await rt.verification.cancel_camera(camera_id, "Camera deleted")
    await rt.cameras.remove(camera_id)
    rt.store.execute("DELETE FROM cameras WHERE id=?", (camera_id,))
    rt.sync_lanes()
    rt.store.audit("camera_deleted", camera_id)
    return {"ok": True}


@router.post("/cameras/{camera_id}/{action}", dependencies=[Depends(operator)])
async def camera_action(
    camera_id: str, action: Literal["start", "stop", "reconnect", "probe"], rt: Runtime = Depends(runtime)
) -> dict:
    values = require_row(rt, "cameras", camera_id)
    if action == "probe":
        return rt.cameras.workers[camera_id].snapshot()
    values["enabled"] = action != "stop"
    check_usb(rt, values)
    await rt.verification.cancel_camera(camera_id, "Camera lifecycle changed")
    rt.store.execute("UPDATE cameras SET enabled=? WHERE id=?", (values["enabled"], camera_id))
    await rt.cameras.replace(values)
    rt.sync_lanes()
    rt.store.audit("camera_" + action, camera_id)
    return {"ok": True}


@router.get("/cameras/{camera_id}/terminal", dependencies=[Depends(authenticated)])
async def terminal(camera_id: str, rt: Runtime = Depends(runtime)) -> Response:
    worker = rt.cameras.workers.get(camera_id)
    if not worker:
        raise HTTPException(404, "Camera not found")
    frame = worker.buffer.latest()
    image = await asyncio.to_thread(worker.jpeg) if frame else None
    now = time.monotonic()
    if (
        not image
        or not frame
        or now - frame.timestamp > 1
        or worker is not rt.cameras.workers.get(camera_id)
        or worker.status != "ONLINE"
    ):
        raise HTTPException(503, "Video unavailable")
    gate = rt.gates.get(camera_id)
    state, box = "TURNSTILE_PAUSED", None
    if rt.config.mode == "demo":
        state = worker.verification_state
        if (
            state == "ACCESS_GRANTED"
            and rt.hardware.snapshot(worker.config["access_point_id"])["state"] != "UNLOCKED"
        ):
            state = "TURNSTILE_READY"
        if state in ("STANDBY", "WAITING_FOR_IDENTIFIER"):
            state = "TURNSTILE_READY"
    elif gate and gate.worker is worker and gate.eligible(worker) and now - gate.display_at < 1:
        state, box = gate.display, gate.box
        if state == "ACCESS_GRANTED" and (
            now - gate.decision_at > 2 or rt.hardware.snapshot(gate.point)["state"] != "UNLOCKED"
        ):
            state = "CLEAR"
    return Response(
        image,
        media_type="image/jpeg",
        headers={
            "X-Lane-State": state,
            "X-Lane-Box": json.dumps(box),
            "X-Lane-Name": quote(worker.config["name"], safe=""),
            "X-Lane-Mode": rt.config.mode,
        },
    )


@router.get("/cameras/{camera_id}/snapshot", dependencies=[Depends(authenticated)])
async def camera_snapshot(camera_id: str, rt: Runtime = Depends(runtime)) -> Response:
    worker = rt.cameras.workers.get(camera_id)
    image = await asyncio.to_thread(worker.jpeg) if worker else None
    if not image:
        raise HTTPException(503, "Camera has no current frame")
    return Response(image, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/cameras/{camera_id}/stream", dependencies=[Depends(authenticated)])
async def stream(camera_id: str, request: Request, rt: Runtime = Depends(runtime)) -> StreamingResponse:
    if camera_id not in rt.cameras.workers:
        raise HTTPException(404, "Camera not found")
    token = request.cookies.get("facepass_session")

    async def frames():
        last_sequence = -1
        while not await request.is_disconnected():
            worker = rt.cameras.workers.get(camera_id)
            if not worker or not user_from_token(rt, token):
                break
            latest = worker.buffer.latest()
            if latest and latest.sequence != last_sequence:
                image = await asyncio.to_thread(worker.jpeg)
                if image:
                    last_sequence = latest.sequence
                    yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + image + b"\r\n"
            await asyncio.sleep(0.1)

    return StreamingResponse(
        frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.get("/users", dependencies=[Depends(authenticated)])
def users(
    search: str = Query(default="", max_length=100), role: str = "", rt: Runtime = Depends(runtime)
) -> list[dict]:
    return rt.store.all(
        "SELECT u.id,u.name,u.identifier,u.role_id,u.active,u.created_at,EXISTS(SELECT 1 FROM biometric_templates b WHERE b.user_id=u.id) AS enrolled,EXISTS(SELECT 1 FROM consent_records c WHERE c.user_id=u.id AND revoked_at IS NULL) AS consent FROM users u WHERE (u.name LIKE ? OR u.identifier LIKE ?) AND (?='' OR u.role_id=?) ORDER BY u.name",
        (f"%{search}%", f"%{search}%", role, role),
    )


def user_values(body: UserInput) -> dict:
    values = body.model_dump(exclude={"password", "pin", "terminal_ids"})
    if body.identifier is None:
        values.pop("identifier")
    if body.face_pay is None:
        values.pop("face_pay")
    if body.password:
        values["password_hash"] = password_hash(body.password)
    if body.pin:
        values["pin_hash"] = password_hash(body.pin)
    return values


def sync_member_grants(db, user_id, terminal_ids):
    if terminal_ids is None:
        return
    desired = set(terminal_ids)
    available = {r[0] for r in db.execute("SELECT id FROM access_points WHERE deleted_at IS NULL")}
    if desired - available:
        raise HTTPException(404, "Terminal no longer available")
    current = db.execute(
        """SELECT id,access_point_id FROM permissions WHERE user_id=?
        AND group_id IS NULL AND schedule_id IS NULL AND valid_from IS NULL AND expires_at IS NULL""",
        (user_id,),
    ).fetchall()
    for key, point in current:
        if point not in desired:
            db.execute("DELETE FROM permissions WHERE id=?", (key,))
    db.executemany(
        "INSERT INTO permissions(id,user_id,access_point_id) VALUES (?,?,?)",
        [(uid(), user_id, p) for p in desired - {r[1] for r in current}],
    )


@router.post("/users", dependencies=[Depends(administrator)], status_code=201)
def add_user(body: UserInput, rt: Runtime = Depends(runtime)) -> dict:
    values = {**user_values(body), "id": uid(), "created_at": utcnow()}
    with rt.store.transaction(immediate=True) as db:
        if "identifier" not in values:
            for _ in range(32):
                code = str(100000 + secrets.randbelow(900000))
                if not db.execute("SELECT 1 FROM users WHERE identifier=?", (code,)).fetchone():
                    values["identifier"] = code
                    break
            else:
                raise HTTPException(503, "Could not allocate a user code")
        db.execute(
            "INSERT INTO users (" + ",".join(values) + ") VALUES (" + ",".join("?" for _ in values) + ")",
            tuple(values.values()),
        )
        sync_member_grants(db, values["id"], body.terminal_ids)
    rt.store.audit("user_added", values["id"])
    return {"id": values["id"], "identifier": values["identifier"]}


@router.put("/users/{user_id}")
async def edit_user(
    user_id: str, body: UserInput, rt: Runtime = Depends(runtime), actor: dict = Depends(administrator)
) -> dict:
    require_row(rt, "users", user_id)
    if user_id == actor["id"] and (body.role_id != "admin" or not body.active):
        raise HTTPException(409, "Cannot disable or demote your own administrator account")
    values = user_values(body)
    with rt.store.transaction() as db:
        db.execute(
            f"UPDATE users SET {','.join(key + '=?' for key in values)} WHERE id=?",
            (*values.values(), user_id),
        )
        sync_member_grants(db, user_id, body.terminal_ids)
        db.execute("DELETE FROM auth_sessions WHERE user_id=?", (user_id,))
    for session in list(rt.verification.active.values()):
        if session.user_id == user_id:
            await rt.verification.cancel_camera(session.camera_id, "User changed")
    rt.store.audit("user_edited", user_id, actor["id"])
    return {"ok": True}


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: str, rt: Runtime = Depends(runtime), actor: dict = Depends(administrator)
) -> dict:
    require_row(rt, "users", user_id)
    if user_id == actor["id"]:
        raise HTTPException(409, "Cannot delete current administrator")
    for session in list(rt.verification.active.values()):
        if session.user_id == user_id:
            await rt.verification.cancel_camera(session.camera_id, "User deleted")
    # Delete attributable historical data, not just the template and profile.
    with rt.store.transaction() as db:
        db.execute("DELETE FROM access_events WHERE user_id=?", (user_id,))
        db.execute("DELETE FROM verification_sessions WHERE user_id=?", (user_id,))
        db.execute("DELETE FROM system_events WHERE actor_id=?", (user_id,))
        db.execute("DELETE FROM users WHERE id=?", (user_id,))
    rt.store.audit("user_deleted", "Personal profile and attributable events deleted", actor["id"])
    return {"ok": True}


@router.get("/roles", dependencies=[Depends(authenticated)])
def roles(rt: Runtime = Depends(runtime)) -> list[dict]:
    return rt.store.all("SELECT * FROM roles")


@router.get("/access-points", dependencies=[Depends(authenticated)])
def points(rt: Runtime = Depends(runtime)) -> list[dict]:
    return rt.doors()


async def save_point(rt: Runtime, body: PointInput, point_id: str | None = None):
    creating = point_id is None
    point_id = point_id or uid()
    value = {**body.model_dump(exclude={"camera_ids"}), "id": point_id}
    async with rt.cameras.lock:
        if not creating:
            require_row(rt, "access_points", point_id)
        changed = {}
        with rt.store.transaction(immediate=True) as db:
            if creating:
                db.execute(
                    "INSERT INTO access_points(id,name,zone_id,enabled,unlock_seconds) "
                    "VALUES (:id,:name,:zone_id,:enabled,:unlock_seconds)", value,
                )
                db.execute(
                    "INSERT INTO hardware_devices(id,access_point_id,kind) VALUES (?,?,'mock')",
                    (uid(), point_id),
                )
            else:
                db.execute(
                    "UPDATE access_points SET name=:name,zone_id=:zone_id,enabled=:enabled,"
                    "unlock_seconds=:unlock_seconds WHERE id=:id", value,
                )
            if body.camera_ids is not None:
                selected = set(body.camera_ids)
                current = {row[0] for row in db.execute(
                    "SELECT id FROM cameras WHERE access_point_id=?", (point_id,)
                )}
                for camera_id in current ^ selected:
                    if camera_id in rt.verification.active or camera_id in rt.payment_cameras:
                        raise HTTPException(409, "Камера зайнята. Дочекайтеся завершення перевірки.")
                    target = point_id if camera_id in selected else None
                    if target:
                        updated = db.execute(
                            "UPDATE cameras SET access_point_id=? WHERE id=? AND checkout=0 "
                            "AND access_point_id IS NULL", (target, camera_id),
                        )
                        if not updated.rowcount:
                            raise HTTPException(409, "Камера недоступна або вже призначена. Оновіть сторінку.")
                    else:
                        db.execute("UPDATE cameras SET access_point_id=NULL WHERE id=?", (camera_id,))
                    changed[camera_id] = target
        for camera_id, target in changed.items():
            worker = rt.cameras.workers.get(camera_id)
            if worker:
                worker.config["access_point_id"] = target
                worker.verification_state = "TURNSTILE_PAUSED"
                worker.last_denial_at = None
                worker.overlay = None
        rt.sync_lanes()
    rt.store.audit("access_point_added" if creating else "access_point_edited", point_id)
    return value


@router.post("/access-points", dependencies=[Depends(administrator)], status_code=201)
async def add_point(body: PointInput, rt: Runtime = Depends(runtime)) -> dict:
    return await save_point(rt, body)


@router.put("/access-points/{point_id}", dependencies=[Depends(administrator)])
async def edit_point(point_id: str, body: PointInput, rt: Runtime = Depends(runtime)) -> dict:
    await save_point(rt, body, point_id)
    return {"ok": True}


@router.delete("/access-points/{point_id}")
async def remove_point(
    point_id: str, rt: Runtime = Depends(runtime), actor: dict = Depends(administrator)
) -> dict:
    async with rt.cameras.lock:
        require_row(rt, "access_points", point_id)
        if any(s.point_id == point_id for s in rt.verification.active.values()):
            raise HTTPException(409, "Terminal busy")
        if rt.hardware.snapshot(point_id)["state"] != "LOCKED":
            raise HTTPException(409, "Terminal busy")
        with rt.store.transaction() as db:
            db.execute("UPDATE access_points SET enabled=0,deleted_at=? WHERE id=?", (utcnow(), point_id))
            db.execute("UPDATE cameras SET access_point_id=NULL WHERE access_point_id=?", (point_id,))
            db.execute("DELETE FROM permissions WHERE access_point_id=?", (point_id,))
            db.execute("DELETE FROM hardware_devices WHERE access_point_id=?", (point_id,))
        for worker in rt.cameras.workers.values():
            if worker.config["access_point_id"] == point_id:
                worker.config["access_point_id"] = None
                worker.verification_state = "TURNSTILE_PAUSED"
                worker.overlay = None
        for camera, gate in list(rt.gates.items()):
            if gate.point == point_id:
                rt.lane_tasks.pop(camera).cancel()
                del rt.gates[camera]
        await rt.hardware.configure(point_id)
        rt.sync_lanes()
        rt.store.audit("access_point_removed", point_id, actor["id"])
    return {"ok": True}


@router.post("/access-points/{point_id}/unlock")
async def manual_unlock(
    point_id: str, rt: Runtime = Depends(runtime), actor: dict = Depends(administrator)
) -> dict:
    point = require_row(rt, "access_points", point_id)
    if not point["enabled"]:
        raise HTTPException(409, "Access point disabled")
    command_id = uid()
    try:
        await rt.hardware.unlock(point_id, point["unlock_seconds"], command_id)
    except Exception:
        rt.store.audit("manual_unlock_failed", point_id, actor["id"])
        raise HTTPException(503, "Actuator unavailable or command not acknowledged")
    event = dict(
        id=command_id,
        user_id=actor["id"],
        camera_id=None,
        access_point_id=point_id,
        session_id=None,
        result="ACCESS_GRANTED",
        reason="Manual administrator override",
        method="manual",
        created_at=utcnow(),
        simulated=int(rt.hardware.snapshot(point_id).get("simulated", False)),
    )
    rt.store.insert("access_events", event)
    rt.store.audit("manual_unlock", point_id, actor["id"])
    rt.bus.publish("access_event", event)
    return rt.hardware.snapshot(point_id)


@router.get("/access-zones", dependencies=[Depends(authenticated)])
def zones(rt: Runtime = Depends(runtime)) -> list[dict]:
    return rt.store.all("SELECT * FROM access_zones")


class NameInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@router.post("/access-zones", dependencies=[Depends(administrator)])
def add_zone(body: NameInput, rt: Runtime = Depends(runtime)) -> dict:
    value = dict(id=uid(), name=body.name)
    rt.store.insert("access_zones", value)
    return value


@router.get("/groups", dependencies=[Depends(authenticated)])
def groups(rt: Runtime = Depends(runtime)) -> list[dict]:
    return rt.store.all("SELECT * FROM user_groups")


@router.post("/groups", dependencies=[Depends(administrator)])
def add_group(body: NameInput, rt: Runtime = Depends(runtime)) -> dict:
    value = dict(id=uid(), name=body.name)
    rt.store.insert("user_groups", value)
    return value


@router.put("/groups/{group_id}/members/{user_id}", dependencies=[Depends(administrator)])
def add_member(group_id: str, user_id: str, rt: Runtime = Depends(runtime)) -> dict:
    require_row(rt, "users", user_id)
    require_row(rt, "user_groups", group_id)
    rt.store.execute("INSERT OR IGNORE INTO user_group_members VALUES (?,?)", (user_id, group_id))
    return {"ok": True}


@router.delete("/groups/{group_id}/members/{user_id}", dependencies=[Depends(administrator)])
def remove_member(group_id: str, user_id: str, rt: Runtime = Depends(runtime)) -> dict:
    rt.store.execute("DELETE FROM user_group_members WHERE user_id=? AND group_id=?", (user_id, group_id))
    return {"ok": True}


@router.get("/schedules", dependencies=[Depends(authenticated)])
def schedules(rt: Runtime = Depends(runtime)) -> list[dict]:
    return rt.store.all("SELECT * FROM access_schedules")


@router.post("/schedules", dependencies=[Depends(administrator)])
def add_schedule(body: ScheduleInput, rt: Runtime = Depends(runtime)) -> dict:
    value = {**body.model_dump(), "id": uid(), "weekdays": ",".join(map(str, body.weekdays))}
    rt.store.insert("access_schedules", value)
    return value


@router.get("/permissions", dependencies=[Depends(authenticated)])
def permissions(rt: Runtime = Depends(runtime)) -> list[dict]:
    return rt.store.all(
        "SELECT p.*,u.name AS user_name,a.name AS point_name FROM permissions p LEFT JOIN users u ON u.id=p.user_id JOIN access_points a ON a.id=p.access_point_id"
    )


@router.post("/permissions", dependencies=[Depends(administrator)], status_code=201)
def add_permission(body: PermissionInput, rt: Runtime = Depends(runtime)) -> dict:
    require_row(rt, "access_points", body.access_point_id)
    value = {**body.model_dump(mode="json"), "id": uid()}
    rt.store.insert("permissions", value)
    rt.store.audit("permission_added", value["id"])
    return value


@router.delete("/permissions/{permission_id}", dependencies=[Depends(administrator)])
def delete_permission(permission_id: str, rt: Runtime = Depends(runtime)) -> dict:
    require_row(rt, "permissions", permission_id)
    rt.store.execute("DELETE FROM permissions WHERE id=?", (permission_id,))
    rt.store.audit("permission_revoked", permission_id)
    return {"ok": True}


@router.post("/enrollment", dependencies=[Depends(operator)], status_code=201)
async def enroll(body: EnrollmentInput, rt: Runtime = Depends(runtime)) -> dict:
    user = require_row(rt, "users", body.user_id)
    worker = rt.cameras.workers.get(body.camera_id)
    if (not worker or worker.status != "ONLINE" or body.camera_id in rt.verification.active
            or body.camera_id in rt.payment_cameras):
        raise HTTPException(409, "Camera unavailable or busy")
    if rt.config.mode == "production" and (
        not rt.vision.ready or worker.config["source_type"] == "synthetic"
    ):
        raise HTTPException(503, "Production enrollment requires models and a real camera")
    if not user["active"]:
        raise HTTPException(409, "User is inactive")
    if not rt.verification.consent(user["id"]):
        rt.store.insert(
            "consent_records",
            dict(id=uid(), user_id=user["id"], granted_at=utcnow(), policy_version=body.policy_version),
        )
    result = rt.verification.create(user, body.camera_id, "enroll")
    rt.verification.active[body.camera_id].hands_free = body.hands_free
    return result


@router.post("/enrollment/{session_id}/cancel", dependencies=[Depends(operator)])
async def cancel_enrollment(session_id: str, rt: Runtime = Depends(runtime)) -> dict:
    for session in list(rt.verification.active.values()):
        if session.id == session_id and session.kind == "enroll":
            await rt.verification.cancel_camera(session.camera_id, "Enrollment cancelled")
            break
    return {"ok": True}


@router.delete("/enrollment/{user_id}", dependencies=[Depends(operator)])
async def revoke(user_id: str, rt: Runtime = Depends(runtime)) -> dict:
    require_row(rt, "users", user_id)
    with rt.store.transaction() as db:
        db.execute(
            "UPDATE consent_records SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
            (utcnow(), user_id),
        )
        db.execute("DELETE FROM biometric_templates WHERE user_id=?", (user_id,))
        db.execute("UPDATE users SET hands_free=0,face_pay=0 WHERE id=?", (user_id,))
    for session in list(rt.verification.active.values()):
        if session.user_id == user_id:
            await rt.verification.cancel_camera(session.camera_id, "Consent revoked")
    rt.store.audit("consent_revoked", "Template deleted", user_id)
    return {"ok": True}


@router.post("/verification", dependencies=[Depends(operator)], status_code=201)
async def verify(body: VerifyInput, request: Request, rt: Runtime = Depends(runtime)) -> dict:
    limiter.check("verify-ip:" + request.client.host, 40)
    limiter.check("verify-subject:" + body.identifier, 8)
    user = rt.store.one("SELECT * FROM users WHERE identifier=? AND active=1", (body.identifier,))
    if not user:
        raise HTTPException(404, "Active claimed identity not found")
    if body.method == "pin":
        return await rt.verification.pin(user, body.camera_id, body.pin)
    return rt.verification.create(user, body.camera_id, demo_result=body.demo_result)


@router.get("/verification/{session_id}", dependencies=[Depends(operator)])
def verification(session_id: str, rt: Runtime = Depends(runtime)) -> dict:
    return rt.verification.get(session_id)


def event_query(
    camera_id: str, access_point_id: str, result: str, since: str, until: str
) -> tuple[str, tuple]:
    clauses, values = [], []
    for column, value, op in [
        ("e.camera_id", camera_id, "="),
        ("e.access_point_id", access_point_id, "="),
        ("e.result", result, "="),
        ("e.created_at", since, ">="),
        ("e.created_at", until, "<="),
    ]:
        if value:
            if column == "e.created_at":
                try:
                    parsed = datetime.fromisoformat(value)
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    value = parsed.astimezone(timezone.utc).isoformat()
                except ValueError:
                    raise HTTPException(422, "Invalid date filter")
            clauses.append(f"{column}{op}?")
            values.append(value)
    return (" WHERE " + " AND ".join(clauses) if clauses else ""), tuple(values)


@router.get("/passage-terminals", dependencies=[Depends(operator)])
def passage_terminals(rt: Runtime = Depends(runtime)) -> list[dict]:
    return rt.store.all(
        """SELECT a.id,a.name || CASE WHEN a.deleted_at IS NULL THEN '' ELSE ' (видалено)' END AS name
           FROM access_points a WHERE a.deleted_at IS NULL OR EXISTS (
           SELECT 1 FROM access_events e JOIN passages p ON e.id=p.event_id
           WHERE e.access_point_id=a.id) ORDER BY a.deleted_at IS NOT NULL,a.name"""
    )


@router.get("/passages", dependencies=[Depends(operator)])
def passages(
    point: str = "",
    direction: Literal["", "in", "out"] = "",
    page: int = Query(default=1, ge=1),
    rt: Runtime = Depends(runtime),
) -> dict:
    rows = rt.store.all(
        """SELECT e.id,e.created_at,u.name,u.identifier,p.direction,p.terminal,p.camera
           FROM access_events e JOIN passages p ON p.event_id=e.id
           LEFT JOIN users u ON u.id=e.user_id
           WHERE (?='' OR e.access_point_id=?) AND (?='' OR p.direction=?)
           ORDER BY e.created_at DESC,e.rowid DESC LIMIT 26 OFFSET ?""",
        (point, point, direction, direction, (page - 1) * 25),
    )
    return {"items": rows[:25], "more": len(rows) > 25}


@router.get("/passages/{event_id}/photo", dependencies=[Depends(operator)])
def passage_photo(event_id: str, rt: Runtime = Depends(runtime)) -> Response:
    row = rt.store.one("SELECT photo FROM passages WHERE event_id=?", (event_id,))
    if not row:
        raise HTTPException(404, "No photo")
    return Response(rt.vault.decrypt(row["photo"]), media_type="image/jpeg")


@router.get("/events", dependencies=[Depends(authenticated)])
def events(
    camera_id: str = "",
    access_point_id: str = "",
    result: str = "",
    since: str = "",
    until: str = "",
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    rt: Runtime = Depends(runtime),
) -> dict:
    where, values = event_query(camera_id, access_point_id, result, since, until)
    rows = rt.store.all(
        "SELECT e.*,u.name AS user_name,a.name AS point_name FROM access_events e LEFT JOIN users u ON u.id=e.user_id LEFT JOIN access_points a ON a.id=e.access_point_id"
        + where
        + " ORDER BY e.created_at DESC LIMIT ? OFFSET ?",
        (*values, limit, (page - 1) * limit),
    )
    total = rt.store.one("SELECT count(*) AS count FROM access_events e" + where, values)["count"]
    return dict(items=rows, total=total, page=page, limit=limit)


@router.get("/events/export", dependencies=[Depends(operator)])
def export(
    camera_id: str = "",
    access_point_id: str = "",
    result: str = "",
    since: str = "",
    until: str = "",
    rt: Runtime = Depends(runtime),
) -> Response:
    where, values = event_query(camera_id, access_point_id, result, since, until)
    rows = rt.store.all(
        "SELECT e.created_at,e.camera_id,e.access_point_id,e.result,e.reason,e.method,e.simulated FROM access_events e"
        + where
        + " ORDER BY e.created_at DESC LIMIT 10000",
        values,
    )
    output = io.StringIO()
    fields = ["created_at", "camera_id", "access_point_id", "result", "reason", "method", "simulated"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                k: "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t", "\r")) else v
                for k, v in row.items()
            }
        )
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="facepass-events.csv"'},
    )


@router.get("/statistics", dependencies=[Depends(authenticated)])
def statistics(rt: Runtime = Depends(runtime)) -> dict:
    counts = rt.store.one(
        "SELECT count(*) AS total,coalesce(sum(result='ACCESS_GRANTED'),0) AS granted FROM access_events"
    )
    return dict(
        events=counts,
        users=rt.store.one("SELECT count(*) AS count FROM users")["count"],
        points=len(rt.doors()),
        active_points=rt.store.one("SELECT count(*) AS count FROM access_points WHERE enabled=1")["count"],
        hourly=rt.store.all(
            "SELECT substr(created_at,1,13) AS hour,count(*) AS count,sum(result='ACCESS_GRANTED') AS granted FROM access_events GROUP BY hour ORDER BY hour DESC LIMIT 24"
        ),
    )


@router.get("/system", dependencies=[Depends(authenticated)])
def system(rt: Runtime = Depends(runtime)) -> dict:
    return dict(
        mode=rt.config.mode,
        version="0.1.0",
        classic_checks=rt.config.classic_checks,
        vision_ready=rt.vision.ready,
        vision_error=rt.vision.error,
        vision=rt.vision.status(),
        inference_provider=rt.vision.provider,
        led_display=rt.led.status() if rt.led else None,
        liveness=rt.vision.liveness.status(),
        hardware="mock",
        **rt.monitor.snapshot(),
        active_sessions=len(rt.verification.active),
        end_to_end_latency_ms=round(rt.verification.last_e2e_ms, 2),
        scheduler_errors=rt.scheduler.errors,
        websocket_dropped=rt.bus.dropped,
    )


@router.get("/system/audit", dependencies=[Depends(administrator)])
def audit(rt: Runtime = Depends(runtime)) -> list[dict]:
    return rt.store.all("SELECT * FROM system_events ORDER BY created_at DESC LIMIT 200")


@router.get("/system/board", dependencies=[Depends(operator)])
async def board(response: Response, rt: Runtime = Depends(runtime)):
    response.headers["Cache-Control"] = "no-store"
    return board_snapshot(rt)


@router.get("/system/readiness", dependencies=[Depends(operator)])
async def readiness(
    expected_cameras: int = Query(default=3, ge=1, le=64),
    require_led: bool = False,
    rt: Runtime = Depends(runtime),
) -> dict:
    return await showcase_readiness(rt, expected_cameras, require_led)


@router.get("/settings", dependencies=[Depends(administrator)])
def settings(rt: Runtime = Depends(runtime)) -> dict:
    setting = rt.store.one("SELECT value FROM settings WHERE key='retention_days'")
    return dict(
        retention_days=int(setting["value"]) if setting else rt.config.retention_days,
        mode=rt.config.mode,
        max_cameras=rt.config.max_cameras,
    )


@router.put("/settings", dependencies=[Depends(administrator)])
def update_settings(body: SettingsInput, rt: Runtime = Depends(runtime)) -> dict:
    rt.store.execute(
        "INSERT INTO settings VALUES ('retention_days',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (str(body.retention_days),),
    )
    rt.store.audit("settings_updated", "Retention policy updated")
    return settings(rt)


@router.get("/hardware", dependencies=[Depends(authenticated)])
def hardware(rt: Runtime = Depends(runtime)) -> list[dict]:
    return rt.doors()


class HardwareInput(BaseModel):
    kind: Literal["mock", "serial"]
    port: str | None = Field(default=None, min_length=1, max_length=100)
    key: str | None = Field(default=None, min_length=32, max_length=128)


@router.put("/hardware/{point_id}", dependencies=[Depends(administrator)])
async def configure_hardware(point_id: str, body: HardwareInput, rt: Runtime = Depends(runtime)) -> dict:
    require_row(rt, "access_points", point_id)
    if body.kind == "serial" and rt.config.mode == "demo":
        raise HTTPException(409, "Physical actuators are blocked in demo mode")
    if body.kind == "serial" and (not body.port or not body.key):
        raise HTTPException(422, "Serial configuration requires a port and shared key")
    value = rt.vault.encrypt(json.dumps(dict(port=body.port, key=body.key)).encode()).decode()
    rt.store.execute(
        "INSERT INTO hardware_devices(id,access_point_id,kind,configuration) VALUES (?,?,?,?) ON CONFLICT(access_point_id) DO UPDATE SET kind=excluded.kind,configuration=excluded.configuration",
        (uid(), point_id, body.kind, value),
    )
    await rt.hardware.configure(point_id)
    rt.sync_lanes()
    rt.store.audit("hardware_configured", point_id)
    return rt.hardware.snapshot(point_id)


@router.post("/demo/cameras/{camera_id}/{action}", dependencies=[Depends(operator)])
async def demo_camera(
    camera_id: str, action: Literal["disconnect", "reconnect"], rt: Runtime = Depends(runtime)
) -> dict:
    if rt.config.mode != "demo":
        raise HTTPException(404, "Demo endpoints unavailable")
    worker = rt.cameras.workers.get(camera_id)
    if not worker:
        raise HTTPException(404, "Camera not found")
    if action == "disconnect":
        worker.forced_offline.set()
        await rt.verification.cancel_camera(camera_id, "Simulated camera disconnect")
    else:
        worker.forced_offline.clear()
    rt.store.audit("demo_" + action, camera_id)
    return {"ok": True}


@router.websocket("/cameras/{camera_id}/live")
async def live_tile(socket: WebSocket, camera_id: str) -> None:
    from urllib.parse import urlparse

    rt: Runtime = socket.app.state.runtime
    origin = socket.headers.get("origin")
    if origin and urlparse(origin).netloc != socket.headers.get("host"):
        await socket.close(code=4403)
        return
    token = socket.cookies.get("facepass_session")
    worker = rt.cameras.workers.get(camera_id)
    checked_until = 0.0
    last_sequence = -1
    try:
        while True:
            now = time.monotonic()
            if now >= checked_until:
                user = await asyncio.to_thread(user_from_token, rt, token)
                if not user or user["role_id"] not in ("admin", "operator", "viewer"):
                    await socket.close(code=4401)
                    return
                if not checked_until:
                    await socket.accept()
                checked_until = now + 1
            if not worker or worker is not rt.cameras.workers.get(camera_id) or worker.status != "ONLINE":
                await socket.close(code=4404)
                return
            frame = worker.buffer.latest()
            if not frame or frame.sequence == last_sequence:
                await asyncio.sleep(0.01)
                continue
            image = await asyncio.to_thread(worker.jpeg)
            if not image:
                await asyncio.sleep(0.02)
                continue
            last_sequence = frame.sequence
            await socket.send_bytes(image)
            # One frame in flight per tile. Slow browsers skip to the latest frame.
            if await asyncio.wait_for(socket.receive_text(), timeout=5) != "next":
                await socket.close(code=1000)
                return
            await asyncio.sleep(max(0, 1 / 30 - (time.monotonic() - now)))
    except (WebSocketDisconnect, RuntimeError, TimeoutError, OSError):
        return


@router.websocket("/ws")
async def websocket(socket: WebSocket) -> None:
    from urllib.parse import urlparse

    rt: Runtime = socket.app.state.runtime
    origin = socket.headers.get("origin")
    if origin and urlparse(origin).netloc != socket.headers.get("host"):
        await socket.close(code=4403)
        return
    token = socket.cookies.get("facepass_session")
    user = user_from_token(rt, token)
    if not user or user["role_id"] not in ("admin", "operator", "viewer"):
        await socket.close(code=4401)
        return
    try:
        queue = rt.bus.subscribe()
    except RuntimeError:
        await socket.close(code=4429)
        return
    await socket.accept()
    try:
        while user_from_token(rt, token):
            try:
                message = await asyncio.wait_for(queue.get(), timeout=5)
            except asyncio.TimeoutError:
                message = {"type": "heartbeat", "data": {"time": utcnow()}}
            await socket.send_json(message)
        await socket.close(code=4401)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        rt.bus.unsubscribe(queue)
