import time
from collections import OrderedDict
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request

from app.core.security import token_digest
from app.services.runtime import Runtime


def runtime(request: Request) -> Runtime:
    return request.app.state.runtime


def user_from_token(rt: Runtime, token: str | None) -> dict | None:
    if not token:
        return None
    user = rt.store.one(
        "SELECT u.*,s.expires_at FROM auth_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND u.active=1",
        (token_digest(token),),
    )
    if not user or datetime.fromisoformat(user["expires_at"]) <= datetime.now(timezone.utc):
        return None
    return user


def authenticated(request: Request, rt: Runtime = Depends(runtime)) -> dict:
    user = user_from_token(rt, request.cookies.get("facepass_session"))
    if not user or user["role_id"] not in ("admin", "operator", "viewer"):
        raise HTTPException(401, "Authentication required")
    return user


def operator(user: dict = Depends(authenticated)) -> dict:
    if user["role_id"] not in ("admin", "operator"):
        raise HTTPException(403, "Operator role required")
    return user


def administrator(user: dict = Depends(authenticated)) -> dict:
    if user["role_id"] != "admin":
        raise HTTPException(403, "Administrator role required")
    return user


class RateLimiter:
    def __init__(self):
        self.buckets: OrderedDict[str, list[float]] = OrderedDict()

    def check(self, key: str, limit: int = 8, period: float = 60) -> None:
        now = time.monotonic()
        values = [value for value in self.buckets.get(key, []) if now - value < period]
        if len(values) >= limit:
            raise HTTPException(
                429, "Too many attempts; retry after one minute", headers={"Retry-After": "60"}
            )
        values.append(now)
        self.buckets[key] = values
        self.buckets.move_to_end(key)
        if len(self.buckets) > 4096:
            self.buckets.popitem(last=False)
