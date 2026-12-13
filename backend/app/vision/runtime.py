"""Select and warm up a single ONNX model before advertising its provider."""

import logging
from functools import lru_cache
from pathlib import Path

import numpy as np

CPU = "CPUExecutionProvider"
CUDA = "CUDAExecutionProvider"
logger = logging.getLogger(__name__)


@lru_cache(maxsize=4)
def preload(directory: Path | None):
    import onnxruntime as ort

    ort.preload_dlls(directory=str(directory) if directory else None)


def create_session(model: Path, device: str, directory: Path | None, size: int, outputs: int):
    import onnxruntime as ort

    def warmup(provider):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2 if size == 112 else 1
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        if provider == CUDA:
            preload(directory)
        # Preserve FP32 precision near the face match and liveness thresholds.
        settings = {"use_tf32": "0"} if provider == CUDA else {}
        session = ort.InferenceSession(str(model), sess_options=options, providers=[(provider, settings)])
        if session.get_providers()[0] != provider:
            raise RuntimeError(f"{model.name}: {provider} failed to initialize")
        session.disable_fallback()
        source = session.get_inputs()[0]
        if source.type != "tensor(float)":
            raise ValueError("Unsupported model input type")
        sample = np.zeros((1, 3, size, size), dtype=np.float32)
        result = session.run(None, {source.name: sample})[0]
        if result.size != outputs or not np.isfinite(result).all():
            raise ValueError(f"{model.name}: invalid warmup output")
        return session

    if device != "cpu" and CUDA in ort.get_available_providers():
        try:
            return warmup(CUDA)
        except Exception:
            if device == "cuda":
                raise
            logger.warning("CUDA warmup failed for %s, retrying on CPU", model.name, exc_info=True)
    elif device == "cuda":
        raise RuntimeError("CUDA unavailable. Use the GPU environment with onnxruntime-gpu.")
    return warmup(CPU)
