from dataclasses import dataclass
from threading import Lock
from time import monotonic

import numpy as np


@dataclass(frozen=True)
class Frame:
    image: np.ndarray
    sequence: int
    timestamp: float


class LatestFrameBuffer:
    """One immutable-by-convention frame reference. Consumers never block producers."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._frame: Frame | None = None
        self._sequence = 0
        self.replaced = 0

    def publish(self, image: np.ndarray) -> None:
        with self._lock:
            self._sequence += 1
            if self._frame is not None:
                self.replaced += 1
            self._frame = Frame(image, self._sequence, monotonic())

    def latest(self) -> Frame | None:
        with self._lock:
            return self._frame

    def clear(self) -> None:
        with self._lock:
            self._frame = None
