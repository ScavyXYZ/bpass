"""Extra pose check for a single matched subject. Not a substitute for PAD."""
import math
import time
from dataclasses import dataclass

import numpy as np


def nose_offset(landmarks):
    """Project nose onto the eye axis, normalized for scale, translation and roll."""
    eyes = np.asarray(landmarks[:2], dtype=np.float64)
    axis = eyes[1] - eyes[0]
    span = float(axis @ axis)
    if not math.isfinite(span) or span < 16**2:
        return None
    offset = float((landmarks[2] - eyes.mean(axis=0)) @ axis / span)
    return offset if math.isfinite(offset) and abs(offset) <= 0.65 else None


@dataclass
class HeadTurn:
    baseline: float | None = None
    turned: bool = False
    started: float = 0
    last: float = 0

    def reset(self):
        self.baseline = None
        self.turned = False
        self.last = self.started = 0

    @property
    def prompt(self):
        if self.baseline is None:
            return "FACE_CENTER"
        return "FACE_RETURN" if self.turned else "FACE_TURN"

    def check(self, obs, now=None):
        now = time.monotonic() if now is None else now
        if now - self.last > 0.75 or now - self.started > 8:
            self.reset()
        x = obs.pose
        if (obs.state != "VERIFYING" or obs.liveness != "LIVE" or obs.embedding is None
                or x is None or not math.isfinite(x)):
            self.reset()
            return False
        self.last = now
        if self.baseline is None:
            if abs(x) <= 0.10:
                self.baseline, self.started = x, now
            return False
        distance = abs(x - self.baseline)
        if distance >= 0.16 and abs(x) >= 0.14:
            self.turned = True
        return self.turned and distance <= 0.075 and abs(x) <= 0.10
