"""Internal prepaid balances. One checkout request scans once and never controls a door."""

import asyncio
import time
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.auth import administrator, operator, runtime, user_from_token
from app.database.store import utcnow
from app.services.runtime import Runtime
from app.verification.manager import ActiveSession
from app.vision.passive import PassivePresence

router = APIRouter(prefix="/payments", tags=["payments"])


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: UUID
    amount: int = Field(strict=True, ge=1, le=99_999_999)


class Charge(Operation):
    camera_id: str = Field(min_length=1, max_length=100)
    demo_user: str | None = None


@router.get("/balances", dependencies=[Depends(operator)])
def balances(rt: Runtime = Depends(runtime)):
    return rt.store.all(
        """SELECT u.id,u.face_pay,COALESCE((SELECT balance FROM wallet_entries
        WHERE user_id=u.id ORDER BY seq DESC LIMIT 1),0) AS balance
        FROM users u WHERE role_id='member'"""
    )


@router.get("", dependencies=[Depends(operator)])
def history(rt: Runtime = Depends(runtime)):
    return rt.store.all(
        """SELECT e.operation_id,e.kind,e.amount,e.balance,e.station,e.created_at,u.name,u.identifier
        FROM wallet_entries e LEFT JOIN users u ON u.id=e.user_id ORDER BY e.seq DESC LIMIT 50"""
    )


def existing(db, body, actor, member=None):
    row = db.execute(
        """SELECT e.*,u.name FROM wallet_entries e LEFT JOIN users u ON u.id=e.user_id
           WHERE e.operation_id=?""",
        (str(body.operation_id),),
    ).fetchone()
    if not row:
        return None
    if (
        row["actor_id"] != actor
        or row["amount"] != body.amount
        or row["camera_id"] != getattr(body, "camera_id", None)
        or (member is not None and member != row["user_id"])
    ):
        raise HTTPException(409, "Номер операції вже використано")
    return dict(row)


def record(store, body, actor, member, *, revision=None):
    # Serialize the balance read, decision and immutable receipt across all checkouts.
    with store.transaction(immediate=True) as db:
        prior = existing(db, body, actor, member)
        if prior:
            return prior
        user = db.execute(
            "SELECT face_pay FROM users WHERE id=? AND active=1 AND role_id='member'", (member,)
        ).fetchone()
        if not user:
            raise HTTPException(409, "Профіль недоступний")
        balance = db.execute(
            "SELECT balance FROM wallet_entries WHERE user_id=? ORDER BY seq DESC LIMIT 1", (member,)
        ).fetchone()
        balance = balance[0] if balance else 0
        camera = station = None
        if isinstance(body, Charge):
            camera = body.camera_id
            row = db.execute(
                """SELECT name FROM cameras WHERE id=? AND checkout=1 AND enabled=1
                AND access_point_id IS NULL""",
                (camera,),
            ).fetchone()
            if (
                not row
                or not user["face_pay"]
                or db.execute("SELECT revision FROM gallery_version").fetchone()[0] != revision
                or not db.execute(
                    """SELECT 1 FROM consent_records c JOIN biometric_templates b ON b.user_id=c.user_id
                        WHERE c.user_id=? AND c.revoked_at IS NULL""",
                    (member,),
                ).fetchone()
            ):
                raise HTTPException(409, "Дані змінилися. Повторіть розпізнавання")
            station = row[0]
            kind = "insufficient"
            if balance >= body.amount:
                balance -= body.amount
                kind = "paid"
        else:
            kind = "credit"
            balance += body.amount
            if balance > 9_999_999_999:
                raise HTTPException(422, "Перевищено максимальний баланс")
        db.execute(
            """INSERT INTO wallet_entries(operation_id,user_id,actor_id,camera_id,station,kind,
               amount,balance,created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
            (str(body.operation_id), member, actor, camera, station, kind, body.amount, balance, utcnow()),
        )
        return existing(db, body, actor, member)


@router.post("/credit/{member}")
def credit(
    member: str, body: Operation, actor: dict = Depends(administrator), rt: Runtime = Depends(runtime)
):
    return record(rt.store, body, actor["id"], member)


async def identify(rt, body, worker, request):
    gallery = rt.payment_gallery
    demo = rt.config.mode == "demo"
    if demo:
        if not body.demo_user:
            raise HTTPException(422, "Виберіть демопрофіль")
        session = ActiveSession("", body.demo_user, body.camera_id, None, "payment")
    elif (
        worker.config["source_type"] not in ("usb", "rtsp", "http")
        or not rt.vision.ready
        or not rt.vision.liveness.status()["available"]
    ):
        raise HTTPException(503, "Для оплати потрібна реальна камера й моделі перевірки")
    if not await gallery.refresh() or not gallery.people:
        raise HTTPException(409, "Немає зареєстрованих облич із дозволом на оплату")
    start = last = time.monotonic()
    candidate = sequence = None
    # A longer, mixed-score sequence did not improve checkout validation.
    passive = PassivePresence(strict=True, classic=rt.config.classic_checks)
    count = 0
    reason = "Обличчя не видно"
    next_frame = start
    while time.monotonic() - start < 12:
        await asyncio.sleep(max(0, next_frame - time.monotonic()))
        next_frame = time.monotonic() + 0.08
        if await request.is_disconnected():
            raise HTTPException(409, "Операцію скасовано")
        if worker.status != "ONLINE" or rt.cameras.workers.get(body.camera_id) is not worker:
            raise HTTPException(409, "Камера каси недоступна")
        frame = worker.buffer.latest()
        if not frame or frame.sequence == sequence or frame.timestamp <= start:
            continue
        sequence = frame.sequence
        if frame.timestamp - last > 0.75:
            count = 0
        last = frame.timestamp
        obs = (
            rt.verification.demo_observation(session)
            if demo
            else await asyncio.to_thread(rt.vision.observe, frame.image)
        )
        if obs.state == "ERROR":
            raise HTTPException(409, "Не вдалося обробити кадр. Кошти не списано")
        if obs.liveness == "SPOOF":
            raise HTTPException(409, "Перевірку живості не пройдено")
        if obs.state != "VERIFYING" or obs.liveness != "LIVE" or obs.embedding is None:
            count = 0
            reason = "У кадрі має бути одне чітке обличчя"
            continue
        if not await gallery.refresh() or time.monotonic() - last > 0.75:
            count = 0
            continue
        match = gallery.match(obs.embedding)
        if not match:
            count = 0
            reason = "Обличчя не розпізнано або оплату не дозволено"
            continue
        if not count or match != candidate:
            passive.reset()
        candidate = match
        count = count + 1 if demo else passive.push(obs, frame.timestamp)
        required = rt.config.liveness_live_frames if demo else rt.config.passive_frames
        reason = "Не вдалося підтвердити живу присутність. Погляньте в камеру при рівному освітленні"
        confirmed = count >= required if demo else passive.confirmed(required)
        if confirmed:
            if time.monotonic() - start > 12:
                break
            return candidate
    raise HTTPException(409, reason + ". Кошти не списано")


@router.post("/charge")
async def charge(
    body: Charge, request: Request, actor: dict = Depends(operator), rt: Runtime = Depends(runtime)
):
    if rt.config.mode != "demo" and body.demo_user is not None:
        raise HTTPException(422, "Демопрофіль недоступний")
    with rt.store.transaction() as db:
        prior = existing(db, body, actor["id"])
    if prior:
        return prior
    camera = body.camera_id
    worker = rt.cameras.workers.get(camera)
    if not worker or not worker.config.get("checkout") or worker.config["access_point_id"]:
        raise HTTPException(409, "Виберіть окрему камеру каси")
    if camera in rt.payment_cameras or camera in rt.verification.active:
        raise HTTPException(409, "Камера зайнята")
    rt.payment_cameras.add(camera)
    if rt.led:
        rt.led.payment_started(camera)
    try:
        member, _, revision = await identify(rt, body, worker, request)
        current = user_from_token(rt, request.cookies.get("facepass_session"))
        if not current or current["id"] != actor["id"] or current["role_id"] not in ("admin", "operator"):
            raise HTTPException(401, "Увійдіть знову")
        if (
            await request.is_disconnected()
            or rt.cameras.workers.get(camera) is not worker
            or worker.status != "ONLINE"
        ):
            raise HTTPException(409, "Операцію скасовано")
        receipt = record(rt.store, body, actor["id"], member, revision=revision)
        if rt.led:
            rt.led.payment_result(camera, receipt["kind"] == "paid")
        return receipt
    except (Exception, asyncio.CancelledError):
        rt.verification.board_alerts.appendleft(dict(
            created_at=utcnow(), camera_id=camera, result="PAYMENT_FAILED"
        ))
        if rt.led:
            rt.led.payment_result(camera, False)
        raise
    finally:
        rt.payment_cameras.discard(camera)
