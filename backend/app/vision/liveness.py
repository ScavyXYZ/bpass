from dataclasses import dataclass
from typing import Literal, Protocol

import numpy as np

LivenessResult = Literal["LIVE", "SPOOF", "UNKNOWN"]


@dataclass(frozen=True)
class LivenessAssessment:
    result: LivenessResult
    score: float | None = None
    reason: str = ""
    model_id: str | None = None


class LivenessProvider(Protocol):
    def assess(self, frame: np.ndarray, box: list[int] | None = None) -> LivenessAssessment: ...
    def status(self) -> dict: ...


class UnavailableLiveness:
    """Missing/failed PAD must never authorize a face unlock."""

    def __init__(self, error: str = "Install liveness models: python scripts/install_models.py --liveness"):
        self.error = error

    def assess(self, frame: np.ndarray, box: list[int] | None = None) -> LivenessAssessment:
        return LivenessAssessment("UNKNOWN", reason=self.error)

    def status(self) -> dict:
        return dict(available=False, provider="UNAVAILABLE", error=self.error)
