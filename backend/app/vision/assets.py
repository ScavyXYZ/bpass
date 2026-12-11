"""Verified OpenCV Zoo assets. Downloads occur only in the explicit installer, never in inference."""

import hashlib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelAsset:
    name: str
    sha256: str
    size: int
    license: str
    folder: str
    download_url: str | None = None

    @property
    def url(self) -> str:
        if self.download_url:
            return self.download_url
        return f"https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/{self.folder}/{self.name}"


YUNET = ModelAsset(
    "face_detection_yunet_2023mar.onnx",
    "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    232589,
    "MIT",
    "face_detection_yunet",
)
SFACE = ModelAsset(
    "face_recognition_sface_2021dec.onnx",
    "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    38696353,
    "Apache-2.0",
    "face_recognition_sface",
)
ASSETS = (YUNET, SFACE)

MINIFAS_V2 = ModelAsset(
    "MiniFASNetV2.onnx",
    "b32929adc2d9c34b9486f8c4c7bc97c1b69bc0ea9befefc380e4faae4e463907",
    1743581,
    "Apache-2.0",
    "face-anti-spoofing",
    "https://github.com/yakhyo/face-anti-spoofing/releases/download/weights/MiniFASNetV2.onnx",
)
MINIFAS_V1SE = ModelAsset(
    "MiniFASNetV1SE.onnx",
    "ebab7f90c7833fbccd46d3a555410e78d969db5438e169b6524be444862b3676",
    1742335,
    "Apache-2.0",
    "face-anti-spoofing",
    "https://github.com/yakhyo/face-anti-spoofing/releases/download/weights/MiniFASNetV1SE.onnx",
)
LIVENESS_ASSETS = (MINIFAS_V2, MINIFAS_V1SE)


def validate_asset(path: Path, asset: ModelAsset) -> str:
    if not path.is_file():
        raise ValueError(f"Missing model: {path}. Run python scripts/install_models.py")
    if path.stat().st_size != asset.size:
        raise ValueError(
            f"Invalid model size: {path.name}; expected {asset.size} bytes (not a Git LFS pointer)"
        )
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != asset.sha256:
        raise ValueError(f"Model SHA-256 mismatch: {path.name}; file was not loaded")
    return digest.hexdigest()
