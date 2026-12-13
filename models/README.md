# Models and licenses

No pretrained weights or real-person media are included. Demo requires none. Production can load these locally provisioned OpenCV Zoo files:

| Component | Filename | Upstream license |
|---|---|---|
| Detection / five landmarks | `face_detection_yunet_2023mar.onnx` | MIT |
| Aligned embedding | `face_recognition_sface_2021dec.onnx` | Apache-2.0 |
| Presentation attack detection | `MiniFASNetV2.onnx` + `MiniFASNetV1SE.onnx` | Apache-2.0 |

Upstream directories and license texts: [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), [YuNet license](https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/LICENSE), [SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface), [SFace license](https://github.com/opencv/opencv_zoo/blob/main/models/face_recognition_sface/LICENSE). These licenses were checked against upstream source, not inferred from the overall repository license. Preserve upstream notices when redistributing weights. No third-party weights are redistributed here.

Obtain the actual binary ONNX files from OpenCV Zoo (Git LFS pointer text is not a model), place them in `models/` or configure `FACEPASS_DETECTOR`/`FACEPASS_RECOGNIZER`, and restart. Record your selected upstream commit, model SHA-256 and license in deployment records. `Get-FileHash models/*.onnx -Algorithm SHA256` produces local hashes. No download script silently trusts unpinned remote weights.

The explicit installer now performs this provisioning: `python scripts/install_models.py`. It pins the exact YuNet/SFace hashes in `backend/app/vision/assets.py`, checks byte lengths, refuses to overwrite invalid existing files and performs a real engine warmup after installation. `--from-dir PATH` imports verified weights without networking; `--check` verifies installed models without downloading. After network access was enabled, both weights were successfully installed, hash-verified and warmed up on CPU. A real detector blank-frame inference test passed; no consented face fixture has been processed. See [real-camera setup](../docs/real-face-verification.md).

The detector uses a fixed 320×320 letterbox, supporting the 2023 static model with OpenCV 5's ONNX engine. SFace uses 112×112 five-landmark alignment and a normalized vector. The [device setting](../docs/configuration.md) applies to SFace and both MiniFASNet sessions. Automatic mode can retry initialization on CPU. OpenCV SFace remains a fallback when strict CUDA mode is off. No per-camera model copies or dynamic batching of the fixed-batch-one model are used.

Implementation references: [OpenCV face pipeline tutorial](https://legacy-docs.opencv.org/4.x/d0/dd4/tutorial_dnn_face.html), [ONNX Runtime CUDA provider requirements](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html). Match CUDA/cuDNN and Python wheel availability to your deployment; GPU telemetry alone is not evidence of CUDA inference.

`VisionEngine.observe()` returns detections only during active enrollment/verification sessions. It requires exactly one face, a minimum crop size, illumination/sharpness checks and successful alignment. Cosine threshold 0.45 is a configurable starting point, not a measured deployment guarantee. Face quality, pose robustness, accuracy, demographic robustness and anti-spoofing have not been validated with real participants here.

`LivenessProvider` is a separate protocol. The installed MiniFASNet ONNX ensemble classifies two context scales locally; both must confidently select LIVE for three consecutive matching frames before policy evaluation. Missing/disabled/failed PAD returns UNKNOWN and never unlocks. No blink heuristic, calibrated probability, accuracy or certification is claimed. Install the additional pinned weights with `python scripts/install_models.py --liveness`. See [face unlock](../docs/face-unlock.md) and `LICENSE-MiniFASNet.txt` for provenance, usage and limitations.
