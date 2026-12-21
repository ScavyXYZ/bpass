"""Local two-scale MiniFASNet PAD. Model scores are not calibrated live-person probabilities."""

import logging
from pathlib import Path

import cv2
import numpy as np

from app.core.config import Config
from app.vision.assets import MINIFAS_V1SE, MINIFAS_V2, validate_asset
from app.vision.liveness import LivenessAssessment, LivenessProvider, UnavailableLiveness
from app.vision.runtime import create_session

logger = logging.getLogger(__name__)


def crop_tensor(image: np.ndarray, box: list[int], scale: float, *, detail: bool = False) -> np.ndarray:
    """BGR, raw float pixels, NCHW 80x80; preserve context rather than an aligned face crop."""
    height, width = image.shape[:2]
    x, y, w, h = box
    if min(w, h) <= 0 or x < 0 or y < 0 or x + w > width or y + h > height:
        raise ValueError("Invalid liveness face bounds")
    # On a narrow sensor both nominal scales may be capped to the same field.
    # Keep distinct contexts around the eye line for the two fixed-size models.
    interpolation = cv2.INTER_LINEAR
    contrast = False
    cy = y + h / 2
    if detail:
        if height <= width:
            interpolation = cv2.INTER_AREA
        elif width < 1.5 * w:
            if scale == 2.7:
                contrast = True
            else:
                cy = y + h * 0.4
        elif scale == 2.7:
            x -= (h - w) / 2
            w = h
            cy = y + h * 0.4
        else:
            y += (h - w * 1.15) / 2
            h = w * 1.15
            cy = y + h * 0.4
    scale = min(scale, (height - 1) / h, (width - 1) / w)
    cx = x + w / 2
    x1, y1 = max(0, int(cx - w * scale / 2)), max(0, int(cy - h * scale / 2))
    x2, y2 = min(width - 1, int(cx + w * scale / 2)), min(height - 1, int(cy + h * scale / 2))
    crop = image[y1 : y2 + 1, x1 : x2 + 1]
    if not crop.size:
        raise ValueError("Empty liveness context")
    pixels = cv2.resize(crop, (80, 80), interpolation=interpolation)
    tensor = np.ascontiguousarray(pixels.transpose(2, 0, 1)[None], dtype=np.float32)
    if contrast:
        return np.clip((tensor - 128) * 1.15 + 128, 0, 255)
    return tensor


def classify(logits: list[np.ndarray], threshold: float, *, context=False) -> LivenessAssessment:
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
    spoof = [p.argmax() != 1 and float(p.max()) >= threshold for p in probabilities]
    if all(spoof):
        return LivenessAssessment("SPOOF", minimum, detail)
    # A disagreement blocks this frame and resets the streak. Only two
    # confident spoof votes end the entire checkout attempt.
    if context and (any(spoof) or max(live_scores) <= 0.5):
        return LivenessAssessment("UNKNOWN", reason=detail + "; context veto")
    if all(int(p.argmax()) == 1 and float(p[1]) >= threshold for p in probabilities):
        return LivenessAssessment("LIVE", minimum, detail)
    return LivenessAssessment("UNKNOWN", minimum, detail + "; models uncertain or disagree")


class MiniFASLiveness:
    detail_enabled = True

    def __init__(
        self,
        v2: Path,
        v1se: Path,
        threshold: float = 0.9,
        device: str = "auto",
        directory: Path | None = None,
    ):
        hashes = [validate_asset(v2, MINIFAS_V2), validate_asset(v1se, MINIFAS_V1SE)]
        self.sessions = [create_session(path, device, directory, 80, 3) for path in (v2, v1se)]
        self.threshold = threshold
        self.model_id = "minifas-ensemble:" + ":".join(hashes)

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
            height, width = frame.shape[:2]
            _, _, w, h = box
            # Only use the additional crops for large reductions (10x the
            # model input). Preserve the existing path on 720p and smaller feeds.
            clipped = self.detail_enabled and min(height, width) >= 800 and width < 2.7 * w and (
                height > width or height < 2.7 * h
            )
            result = classify(logits, self.threshold, context=clipped)
            if clipped and result.score is not None and result.result != "SPOOF":
                logits = [
                    s.run(None, {s.get_inputs()[0].name: crop_tensor(frame, box, scale, detail=True)})[0]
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
            provider=" / ".join(dict.fromkeys(s.get_providers()[0] for s in self.sessions)),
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
        provider = MiniFASLiveness(
            config.liveness_v2,
            config.liveness_v1se,
            config.liveness_threshold,
            config.device,
            config.cuda_dll_dir,
        )
        provider.detail_enabled = not config.classic_checks
        return provider
    except Exception as exc:
        logger.exception("liveness_models_not_ready")
        return UnavailableLiveness(f"Liveness loading failed: {exc}")
