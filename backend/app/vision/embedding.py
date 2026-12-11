"""Optional ONNX Runtime execution provider with CPU fallback and bounded parallelism."""

import logging
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class OnnxEmbedding:
    def __init__(self, model: Path):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        options.enable_mem_pattern = True
        providers = ort.get_available_providers()
        selected = (
            ["CUDAExecutionProvider", "CPUExecutionProvider"]
            if "CUDAExecutionProvider" in providers
            else ["CPUExecutionProvider"]
        )
        try:
            self.session = ort.InferenceSession(str(model), sess_options=options, providers=selected)
        except Exception:
            logger.warning("onnx_gpu_unavailable_using_cpu")
            self.session = ort.InferenceSession(
                str(model), sess_options=options, providers=["CPUExecutionProvider"]
            )
        self.input_name = self.session.get_inputs()[0].name
        self.provider = self.session.get_providers()[0]
        self.feature(np.zeros((112, 112, 3), dtype=np.uint8))

    def feature(self, aligned: np.ndarray) -> np.ndarray:
        # Match OpenCV SFace blobFromImage: RGB float32 pixels, no scale/mean subtraction.
        tensor = np.ascontiguousarray(
            cv2.cvtColor(aligned, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)[None], dtype=np.float32
        )
        return self.session.run(None, {self.input_name: tensor})[0].flatten().astype(np.float32)
