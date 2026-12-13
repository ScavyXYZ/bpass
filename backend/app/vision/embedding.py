"""Optional ONNX Runtime execution provider with CPU fallback and bounded parallelism."""

from pathlib import Path

import cv2
import numpy as np

from app.vision.runtime import create_session


class OnnxEmbedding:
    def __init__(self, model: Path, device: str = "auto", directory: Path | None = None):
        self.session = create_session(model, device, directory, 112, 128)
        self.input_name = self.session.get_inputs()[0].name
        self.provider = self.session.get_providers()[0]

    def feature(self, aligned: np.ndarray) -> np.ndarray:
        # Match OpenCV SFace blobFromImage: RGB float32 pixels, no scale/mean subtraction.
        tensor = np.ascontiguousarray(
            cv2.cvtColor(aligned, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)[None], dtype=np.float32
        )
        return self.session.run(None, {self.input_name: tensor})[0].flatten().astype(np.float32)
