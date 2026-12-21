from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FACEPASS_", env_file=".env", extra="ignore")
    mode: Literal["demo", "production"] = "demo"
    device: Literal["auto", "cpu", "cuda"] = "auto"
    cuda_dll_dir: Path | None = None
    led_port: str | None = None
    led_points: list[str] = Field(default_factory=list, max_length=5)
    led_checkout_camera: str | None = None
    data_dir: Path = Path("data")
    admin_password: str | None = None
    detector: Path = Path("models/face_detection_yunet_2023mar.onnx")
    recognizer: Path = Path("models/face_recognition_sface_2021dec.onnx")
    liveness_enabled: bool = True
    liveness_v2: Path = Path("models/MiniFASNetV2.onnx")
    liveness_v1se: Path = Path("models/MiniFASNetV1SE.onnx")
    liveness_threshold: float = Field(default=0.9, ge=0.8, le=0.999)
    liveness_live_frames: int = Field(default=3, ge=2, le=10)
    secure_cookie: bool = False
    session_minutes: int = Field(default=60, ge=1, le=1440)
    retention_days: int = Field(default=30, ge=1, le=3650)
    similarity_threshold: float = Field(default=0.45, ge=0.1, le=1)
    max_cameras: int = Field(default=16, ge=1, le=64)
    turnstile_users: list[str] = Field(default_factory=list)
    prototype: bool = False
    classic_checks: bool = False
    turnstile_file: Path | None = None
    turnstile_cameras: list[str] = Field(default_factory=lambda: ["webcam-local"])

    @model_validator(mode="after")
    def load_participants(self):
        if self.led_checkout_camera and len(self.led_points) > 4:
            raise ValueError("Checkout indication uses channel 5; select up to four terminal channels")
        if self.turnstile_file:
            lines = self.turnstile_file.read_text(encoding="utf-8-sig").splitlines()
            self.turnstile_users = list(dict.fromkeys(line.strip() for line in lines if line.strip()))
            if not self.turnstile_users:
                raise ValueError("Empty turnstile participant file")
        if len(self.turnstile_users) > 5000:
            raise ValueError("Maximum 5000 turnstile participants")
        return self

    turnstile_threshold: float = Field(default=0.60, ge=0.5, le=1)
    turnstile_margin: float = Field(default=0.08, ge=0.01, le=1)

    @property
    def passive_frames(self) -> int:
        from app.vision.passive import PassivePresence

        if self.classic_checks:
            return self.liveness_live_frames
        return max(self.liveness_live_frames, PassivePresence.minimum_frames)

    @property
    def directory(self) -> Path:
        return self.data_dir / self.mode
