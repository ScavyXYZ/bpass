from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class CameraInput(BaseModel):
    checkout: bool = False
    name: str = Field(min_length=1, max_length=80)
    source_type: Literal["synthetic", "usb", "virtual", "rtsp", "http", "file"] = "synthetic"
    source: str = Field(default="1", min_length=1, max_length=2048)
    width: int = Field(default=1280, ge=160, le=1920)
    height: int = Field(default=720, ge=120, le=1080)
    capture_fps: float = Field(default=20, ge=1, le=30)
    inference_fps: float = Field(default=8, ge=1, le=15)
    access_point_id: str | None = None
    enabled: bool = True
    priority: int = Field(default=1, ge=1, le=5)
    reconnect_timeout: float = Field(default=3, ge=1, le=60)

    @model_validator(mode="after")
    def validate_source(self) -> "CameraInput":
        if self.checkout and self.access_point_id is not None:
            raise ValueError("A checkout camera cannot operate a turnstile")
        if self.source == "[configured]":
            return self
        if self.source_type in ("usb", "virtual") and not (
            self.source.isascii() and self.source.isdigit() and len(self.source) <= 3
        ):
            raise ValueError("USB/virtual source must be a nonnegative device index")
        if self.source_type in ("rtsp", "http"):
            from urllib.parse import urlparse

            parsed = urlparse(self.source)
            allowed = ("rtsp", "rtsps") if self.source_type == "rtsp" else ("http", "https")
            if parsed.scheme not in allowed or not parsed.hostname:
                raise ValueError("Source must use its declared network protocol")
        return self


class UserInput(BaseModel):
    face_pay: bool | None = None
    terminal_ids: list[str] | None = None
    name: str = Field(min_length=1, max_length=100)
    identifier: str | None = Field(default=None, min_length=1, max_length=100)
    role_id: Literal["admin", "operator", "viewer", "member"] = "member"
    password: str | None = Field(default=None, min_length=12, max_length=128)
    pin: str | None = Field(default=None, pattern=r"^\d{6,12}$")
    active: bool = True


class LoginInput(BaseModel):
    identifier: str = Field(max_length=100)
    password: str = Field(max_length=128)


class PointInput(BaseModel):
    camera_ids: list[str] | None = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=100)
    zone_id: str | None = None
    enabled: bool = True
    unlock_seconds: float = Field(default=3, ge=1, le=10)


class PermissionInput(BaseModel):
    user_id: str | None = None
    group_id: str | None = None
    access_point_id: str
    schedule_id: str | None = None
    valid_from: datetime | None = None
    expires_at: datetime | None = None

    @field_validator("valid_from", "expires_at")
    @classmethod
    def aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("Timestamp must include UTC offset")
        return value

    @model_validator(mode="after")
    def valid(self) -> "PermissionInput":
        if bool(self.user_id) == bool(self.group_id):
            raise ValueError("Specify exactly one user_id or group_id")
        if self.valid_from and self.expires_at and self.expires_at <= self.valid_from:
            raise ValueError("Expiry must follow valid_from")
        return self


class VerifyInput(BaseModel):
    identifier: str = Field(max_length=100)
    camera_id: str
    method: Literal["face", "pin"] = "face"
    pin: str | None = Field(default=None, max_length=12)
    demo_result: Literal["match", "mismatch", "spoof", "uncertain"] = "match"


class EnrollmentInput(BaseModel):
    hands_free: bool = False
    user_id: str
    camera_id: str
    consent: Literal[True]
    policy_version: Literal["1.0"] = "1.0"


class SettingsInput(BaseModel):
    retention_days: int = Field(ge=1, le=3650)


class ScheduleInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    weekdays: list[int] = Field(default=[0, 1, 2, 3, 4, 5, 6], min_length=1, max_length=7)
    start_minute: int = Field(default=0, ge=0, le=1439)
    end_minute: int = Field(default=1440, ge=1, le=1440)

    @model_validator(mode="after")
    def check(self) -> "ScheduleInput":
        if any(day not in range(7) for day in self.weekdays) or self.end_minute <= self.start_minute:
            raise ValueError("Use weekdays 0–6 and same-day increasing time range (UTC)")
        return self
