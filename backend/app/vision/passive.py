"""Passive presence evidence for one continuously matched identity."""
import math
import time
from collections import deque


class PassivePresence:
    # The score is the lower of the two PAD scores. LIVE also enforces the
    # operator's configured threshold on each model independently.
    minimum_score = 0.90
    strong_score = 0.99
    minimum_frames = 5
    max_frames = 10  # Upper limit of Config.liveness_live_frames

    def __init__(self, *, strict=False, classic=False):
        self.classic = classic
        self.strict = strict
        self.reset()

    def reset(self):
        self.samples = deque(maxlen=self.max_frames)
        self.last = None

    def push(self, obs, now=None):
        now = time.monotonic() if now is None else now
        if self.last is not None and not 0 <= now - self.last <= 0.75:
            self.reset()
        score = obs.liveness_score
        threshold = self.strong_score if self.strict and not self.classic else self.minimum_score
        if (obs.liveness != "LIVE" or obs.state != "VERIFYING" or obs.embedding is None
                or score is None or not math.isfinite(score) or not threshold <= score <= 1):
            self.reset()
            return 0
        # The lane hands off its last observation to the verification manager.
        # Repeated frames never advance the count or refresh the deadline.
        key = hash(obs.embedding.tobytes())
        if all(k != key for k, _, _ in self.samples):
            self.last = now
            self.samples.append((key, now, score))
        return len(self.samples)

    def confirmed(self, required):
        if self.classic:
            return len(self.samples) >= max(2, required)
        required = max(required, self.minimum_frames)
        if len(self.samples) < required:
            return False
        window = list(self.samples)
        if all(s >= self.strong_score for _, _, s in window[-required:]):
            return True
        # Dense bursts of correlated frames gave false positives in print tests.
        # Do not enable mixed scores unless even the last five span 450 ms.
        if window[-1][1] - window[-self.minimum_frames][1] < 0.45:
            return False
        # Sparse sampling can miss a failed PAD check between observations.
        # Require six distinct frames in 750 ms and a strong result within 600 ms,
        # while retaining the original majority test on the most recent window.
        if len(window) < 6 or window[-1][1] - window[-6][1] > 0.75:
            return False
        if not any(score >= self.strong_score and window[-1][1] - t < 0.60
                   for _, t, score in window[-required:]):
            return False
        # Include additional evidence to cover 600 ms in total.
        start = len(window) - required
        while start and window[-1][1] - window[start][1] < 0.60:
            start -= 1
        span = window[-1][1] - window[start][1]
        scores = [s for _, _, s in window[start:]]
        return (
            0.60 <= span <= 2.0
            and sum(s >= 0.95 for s in scores) > len(scores) // 2
        )
