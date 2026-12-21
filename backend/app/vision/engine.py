"""API-independent single shared YuNet/SFace pipeline. Never performs a gallery search."""

import threading
import logging
import time
from dataclasses import dataclass

import cv2
import numpy as np

from app.core.config import Config
from app.vision.assets import SFACE, YUNET, validate_asset
from app.vision.anti_spoof import load_liveness
from app.vision.embedding import OnnxEmbedding
from app.vision.motion import nose_offset
from app.vision.liveness import LivenessProvider, UnavailableLiveness

logger = logging.getLogger(__name__)


@dataclass
class Observation:
    state: str
    reason: str
    embedding: np.ndarray | None = None
    box: list[int] | None = None
    quality: float = 0
    liveness: str = "UNKNOWN"
    detection_confidence: float | None = None
    liveness_score: float | None = None
    liveness_reason: str = ""
    liveness_model: str | None = None
    pose: float | None = None


class VisionEngine:
    def __init__(self, config: Config, liveness: LivenessProvider | None = None):
        self.lock = threading.Lock()
        self.device = config.device
        self.liveness = liveness or UnavailableLiveness()
        self.detector = None
        self.recognizer = None
        self.embedding = None
        self.provider = "UNAVAILABLE"
        self.model_id: str | None = None
        self.model_hashes: dict[str, str] = {}
        self.warmup_ms: float | None = None
        self.error: str | None = None
        if config.detector.is_file() and config.recognizer.is_file():
            try:
                started = time.perf_counter()
                self.model_hashes = {
                    "detector": validate_asset(config.detector, YUNET),
                    "recognizer": validate_asset(config.recognizer, SFACE),
                }
                self.detector = cv2.FaceDetectorYN.create(
                    str(config.detector), "", (320, 320), 0.9, 0.3, 1000
                )
                try:
                    self.embedding = OnnxEmbedding(config.recognizer, config.device, config.cuda_dll_dir)
                    self.provider = self.embedding.provider + " / YuNet CPU"
                except ImportError:
                    if config.device == "cuda":
                        raise
                except Exception:
                    if config.device == "cuda":
                        raise
                    logger.exception("onnx_embedding_failed_using_opencv")
                    self.embedding = None
                if self.embedding is None:
                    self.recognizer = cv2.FaceRecognizerSF.create(str(config.recognizer), "")
                    self.provider = "CPU / OpenCV DNN"
                    self.recognizer.feature(np.zeros((112, 112, 3), dtype=np.uint8))
                # Warm up the detection model once, no per-camera instances.
                self.detector.detect(np.zeros((320, 320, 3), dtype=np.uint8))
                self.model_id = "sface:" + self.model_hashes["recognizer"]
                self.warmup_ms = round((time.perf_counter() - started) * 1000, 2)
            except Exception as exc:
                self.detector = self.recognizer = None
                self.embedding = None
                self.provider = "UNAVAILABLE"
                self.model_id = None
                self.error = f"Model loading failed: {exc}"
                logger.exception("face_models_not_ready")
        else:
            self.error = "YuNet/SFace model files unavailable"
        if self.ready and liveness is None:
            self.liveness = load_liveness(config)

    def status(self) -> dict:
        return dict(
            ready=self.ready,
            requested_device=self.device,
            provider=self.provider,
            model_id=self.model_id,
            hashes=self.model_hashes,
            warmup_ms=self.warmup_ms,
            error=self.error,
            liveness_available=self.liveness.status()["available"],
            liveness=self.liveness.status(),
        )

    @property
    def ready(self) -> bool:
        return self.detector is not None and (self.recognizer is not None or self.embedding is not None)

    def observe(self, image: np.ndarray) -> Observation:
        if not self.ready:
            return Observation("ERROR", self.error or "Models unavailable")
        if image.ndim != 3 or image.shape[2] != 3 or image.size == 0 or image.dtype != np.uint8:
            return Observation("CHECKING_QUALITY", "Expected a nonempty uint8 BGR image")
        with self.lock:
            # Fixed 320x320 letterbox also supports the static-shape YuNet ONNX on OpenCV 5.
            height, width = image.shape[:2]
            scale = 320 / max(height, width)
            interpolation = cv2.INTER_LINEAR
            # Limit the short edge for large, nearly square camera feeds.
            # Area filtering avoids aliasing during the large reduction.
            short = min(height, width)
            if short > 3 * 256 and short * scale >= 256:
                scale = 256 / short
                interpolation = cv2.INTER_AREA
            size = (max(1, int(width * scale)), max(1, int(height * scale)))
            small = cv2.resize(image, size, interpolation=interpolation)
            small = cv2.copyMakeBorder(
                small, 0, 320 - small.shape[0], 0, 320 - small.shape[1], cv2.BORDER_CONSTANT
            )
            _, faces = self.detector.detect(small)
            if faces is None or len(faces) == 0:
                return Observation("WAITING_FOR_IDENTIFIER", "No face in frame")
            if len(faces) != 1:
                return Observation("CHECKING_QUALITY", "Exactly one face must be visible")
            face = faces[0].copy()
            face[:14] /= scale
            box = [int(v) for v in face[:4]]
            x, y, w, h = box
            right, bottom = x + w, y + h
            if x < 0 or y < 0 or right > image.shape[1] or bottom > image.shape[0]:
                return Observation("CHECKING_QUALITY", "Keep the entire face inside the camera view", box=box)
            crop = image[y:bottom, x:right]
            if crop.size == 0 or min(w, h) < 80:
                return Observation("CHECKING_QUALITY", "Move closer to the camera", box=box)
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            brightness = float(gray.mean())
            if not 40 < brightness < 220:
                return Observation("CHECKING_QUALITY", "Too dark" if brightness <= 40 else "Too bright", box=box)
            # Assess detail at SFace's 112px scale. Integer area reductions
            # use the fast box filter for large crops, without aliasing fine noise.
            # Neither recognition nor PAD consumes the resized quality image.
            if min(w, h) > 112:
                step = min(w, h) // 112
                if step >= 2:
                    rows, cols = h // step, w // step
                    gray = cv2.resize(gray[:rows * step, :cols * step], (cols, rows),
                                      interpolation=cv2.INTER_AREA)
                if min(gray.shape) > 112:
                    ratio = 112 / min(gray.shape)
                    gray = cv2.resize(gray, None, fx=ratio, fy=ratio, interpolation=cv2.INTER_AREA)
            sharpness = float(cv2.Laplacian(gray, cv2.CV_32F).var())
            if sharpness < 35:
                return Observation("CHECKING_QUALITY", "Face blurred", box=box, quality=sharpness)
            # Five landmark alignment is provided by SFace, no raw image persisted.
            if self.recognizer:
                aligned = self.recognizer.alignCrop(image, face)
            else:
                landmarks = face[4:14].reshape(5, 2)
                target = np.array(
                    [
                        [38.2946, 51.6963],
                        [73.5318, 51.5014],
                        [56.0252, 71.7366],
                        [41.5493, 92.3655],
                        [70.7299, 92.2041],
                    ],
                    dtype=np.float32,
                )
                transform, _ = cv2.estimateAffinePartial2D(landmarks, target, method=cv2.LMEDS)
                if transform is None:
                    return Observation("CHECKING_QUALITY", "Face alignment uncertain", box=box)
                aligned = cv2.warpAffine(image, transform, (112, 112))
            # Pool both orientations before normalization. They represent one
            # observation, with just one PAD assessment on the original frame.
            def describe(view):
                if self.embedding:
                    return self.embedding.feature(view)
                return self.recognizer.feature(view).flatten().astype(np.float32)

            feature = describe(aligned) + describe(cv2.flip(aligned, 1))
            norm = float(np.linalg.norm(feature))
            if not np.isfinite(feature).all() or norm < 1e-8:
                return Observation("ERROR", "Embedding model returned an invalid vector", box=box)
            feature /= norm
            assessment = self.liveness.assess(image, box)
            return Observation(
                "VERIFYING",
                "Quality passed",
                feature,
                box,
                sharpness,
                assessment.result,
                float(face[-1]),
                assessment.score,
                assessment.reason,
                assessment.model_id,
                nose_offset(face[4:14].reshape(5, 2)),
            )

    @staticmethod
    def similarity(claimed_template: np.ndarray, candidate: np.ndarray) -> float:
        if claimed_template.shape != candidate.shape:
            return -1
        return float(
            np.dot(claimed_template, candidate)
            / max(np.linalg.norm(claimed_template) * np.linalg.norm(candidate), 1e-8)
        )
