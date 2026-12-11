"""Local two-scale MiniFASNet PAD. Model scores are not calibrated live-person probabilities."""

import logging
from pathlib import Path

import cv2
import numpy as np

from app.core.config import Config
from app.vision.assets import MINIFAS_V1SE, MINIFAS_V2, validate_asset
from app.vision.liveness import LivenessAssessment, LivenessProvider, UnavailableLiveness

logger = logging.getLogger(__name__)


def crop_tensor(image: np.ndarray, box: list[int], scale: float) -> np.ndarray:
    """BGR, raw float pixels, NCHW 80x80; preserve context rather than an aligned face crop."""
    height, width = image.shape[:2]
    x, y, w, h = box
    if min(w, h) <= 0 or x < 0 or y < 0 or x + w > width or y + h > height:
        raise ValueError("Invalid liveness face bounds")
    scale = min(scale, (height - 1) / h, (width - 1) / w)
    cx, cy = x + w / 2, y + h / 2
    x1, y1 = max(0, int(cx - w * scale / 2)), max(0, int(cy - h * scale / 2))
    x2, y2 = min(width - 1, int(cx + w * scale / 2)), min(height - 1, int(cy + h * scale / 2))
    crop = image[y1 : y2 + 1, x1 : x2 + 1]
    if not crop.size:
        raise ValueError("Empty liveness context")
    return np.ascontiguousarray(cv2.resize(crop, (80, 80)).transpose(2, 0, 1)[None], dtype=np.float32)


def classify(logits: list[np.ndarray], threshold: float) -> LivenessAssessment:
    probabilities = []
    for value in logits:
        value = np.asarray(value, dtype=np.float32).reshape(-1)
        if value.shape != (3,) or not np.isfinite(value).all():
            return LivenessAssessment("UNKNOWN", reason="Invalid anti-spoof model output")
        exp = np.exp(value - value.max())
        probabilities.append(exp / exp.sum())
    if len(probabilities) != 2:
        return LivenessAssessment("UNKNOWN", reason="Both anti-spoof models are required")
    live_scores = [float(p[1]) for p in probabilities]
    minimum = min(live_scores)
    detail = f"MiniFASNet live scores {live_scores[0]:.3f}/{live_scores[1]:.3f}; threshold {threshold:.2f}"
    if all(int(p.argmax()) == 1 and float(p[1]) >= threshold for p in probabilities):
        return LivenessAssessment("LIVE", minimum, detail)
    if all(int(p.argmax()) != 1 and float(p.max()) >= threshold for p in probabilities):
        return LivenessAssessment("SPOOF", minimum, detail)
    return LivenessAssessment("UNKNOWN", minimum, detail + "; models uncertain or disagree")


class MiniFASLiveness:
    def __init__(self, v2: Path, v1se: Path, threshold: float = 0.9):
        import onnxruntime as ort

        hashes = [validate_asset(v2, MINIFAS_V2), validate_asset(v1se, MINIFAS_V1SE)]
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        # Tiny CPU PAD models avoid competing with a GPU embedding pipeline.
        self.sessions = [
            ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])
            for path in (v2, v1se)
        ]
        self.threshold = threshold
        self.model_id = "minifas-ensemble:" + ":".join(hashes)
        for session in self.sessions:
            if session.get_inputs()[0].type != "tensor(float)":
                raise ValueError("Unsupported liveness input type")
            result = session.run(None, {session.get_inputs()[0].name: np.zeros((1, 3, 80, 80), np.float32)})[
                0
            ]
            if result.size != 3 or not np.isfinite(result).all():
                raise ValueError("Invalid liveness model warmup output")

    def assess(self, frame: np.ndarray, box: list[int] | None = None) -> LivenessAssessment:
        if box is None:
            return LivenessAssessment(
                "UNKNOWN", reason="Face bounds are required for context crops", model_id=self.model_id
            )
        try:
            logits = [
                s.run(None, {s.get_inputs()[0].name: crop_tensor(frame, box, scale)})[0]
                for s, scale in zip(self.sessions, (2.7, 4.0))
            ]
            result = classify(logits, self.threshold)
            return LivenessAssessment(result.result, result.score, result.reason, self.model_id)
        except Exception:
            logger.exception("liveness_inference_failed")
            return LivenessAssessment("UNKNOWN", reason="Liveness inference failed", model_id=self.model_id)

    def status(self) -> dict:
        return dict(
            available=True,
            provider="CPUExecutionProvider",
            model_id=self.model_id,
            threshold=self.threshold,
            error=None,
        )


def load_liveness(config: Config) -> LivenessProvider:
    if not config.liveness_enabled:
        return UnavailableLiveness("Liveness disabled; face unlock remains blocked")
    if not config.liveness_v2.is_file() or not config.liveness_v1se.is_file():
        return UnavailableLiveness()
    try:
        return MiniFASLiveness(config.liveness_v2, config.liveness_v1se, config.liveness_threshold)
    except Exception as exc:
        logger.exception("liveness_models_not_ready")
        return UnavailableLiveness(f"Liveness loading failed: {exc}")
