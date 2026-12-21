# Real face verification

> [Чинна інструкція](uk/recognition.md) · [Current guide](en/recognition.md) · [Index](README.md)
>
> Стенд / Showcase · 3 входи / entrances + 1 каса / checkout · `classic_checks=True` · [режими / modes](en/recognition.md)

## Installation and current evidence

`scripts/install_models.py` downloads the actual YuNet/SFace ONNX binaries from OpenCV Zoo, validates pinned byte counts/SHA-256, publishes complete files atomically without overwriting user files, then loads and warms up the engine. It does not download at application startup or send images to a remote service.

```powershell
.\.venv\Scripts\python.exe scripts\install_models.py --liveness
.\.venv\Scripts\python.exe scripts\install_models.py --liveness --check
```

The SHA-256/size pins come from the official [YuNet LFS pointer](https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx) and [SFace LFS pointer](https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx). Hash pins protect against mutable upstream URLs. Licenses and provenance are documented in `models/README.md`.

**Historical run (2026-12-07):** network access is enabled. Both pinned model binaries were downloaded and SHA-256 verified. YuNet detection and SFace embedding loaded and warmed up successfully on CPUExecutionProvider. The actual-model blank-frame inference test passed (no face detected). The model test suite reports 8 passed / 1 skipped; the remaining skip requires an explicitly consented real face image. Face verification accuracy, a live user enrollment and PAD are not validated by this check.

For an offline host, transfer all four required ONNX files from a connected machine, then run:

```powershell
.\.venv\Scripts\python.exe scripts\install_models.py --liveness --from-dir D:\TransferredModels
```

A Git LFS text pointer, wrong-sized file or hash mismatch is rejected. An invalid existing file is preserved; inspect and move it yourself before trying a clean install. No untrusted file is silently replaced or loaded.

## Real camera workflow

```powershell
.\.venv\Scripts\python.exe scripts\run_camera.py --check
.\.venv\Scripts\python.exe scripts\run_camera.py --camera 0
```

The launcher refuses to start without valid loaded models. It uses the production workspace and port 8001, prompts for an initial administrator password if needed, creates a local USB camera and mock entrance if absent, and preserves existing configuration. A different `--camera` does not silently overwrite a saved source; edit it through the UI. No synthetic identity users or artificial outcomes are added.

Open `http://127.0.0.1:8001/console/`, log in as `admin`, create your member profile, and voluntarily enroll with the USB webcam. Only during enrollment, look straight ahead, turn slightly to either side, then face forward again within eight seconds. Enrollment captures three consistent LIVE samples and encrypts the resulting template. See the [offline results and limitations](recognition-uk.md). Use **Термінали → Перегляд** to monitor automatic identification. The [console guide](console.md) covers permissions and consent. Claimed-profile 1:1 checks remain available via the verification API.

Session results include `face_match`, `similarity`, `liveness`, `model_id`, quality and detection confidence. Cosine similarity is **not a probability or percentage confidence**. The model ID includes the exact SFace SHA-256; incompatible legacy templates require re-enrollment. Schema migration 002 adds result evidence without discarding existing events or templates.

Face comparison happens separately from authorization. MiniFASNetV2/V1SE now assess live presence. The default policy requires at least five distinct matching LIVE frames and [a sustained high score from both models](face-unlock.md), without a gesture. Permissions are checked before unlock. UNKNOWN waits for a clearer frame and never grants access. There is no liveness bypass switch. See [face unlock](face-unlock.md) for the installed model provenance and experimental RGB PAD limitations.

## Explicit image-pair diagnostic

```powershell
.\.venv\Scripts\python.exe scripts\check_face.py --reference reference.jpg --probe probe.jpg --consent
```

Both images must be yours or have permission for this processing. The command compares only the supplied reference and probe, reports actual provider/hash/warmup and inference time, saves no embeddings/images, and never commands hardware. `--output artifacts/face-check.json` optionally writes a new metrics report without overwriting an existing file. Image files cannot prove live presence.

For opt-in integration tests with a permitted image:

```powershell
$env:FACEPASS_TEST_REFERENCE = 'reference.jpg'
$env:FACEPASS_TEST_CONSENT = 'true'
.\.venv\Scripts\python.exe scripts\test.py
```

Self-comparison validates pipeline execution, not accuracy against impersonators or production false-accept rates. Use separately consented positive/negative samples and a deployment-specific validation protocol before claiming accuracy.
