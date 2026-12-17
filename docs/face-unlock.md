# Face-based door unlock

bpass uses YuNet/SFace and a local two-model MiniFASNet presentation-attack detection (PAD) ensemble for real face-based unlock. The currently configured controller is **mock**: the UI door changes state; no physical relay is connected.

## Test with your enrolled profile

Open `http://127.0.0.1:8001/console/` and log in with your existing administrator account.

1. In **Користувачі → Змінити**, grant access to the terminal assigned to the camera. Follow the [console guide](console.md) for enrollment.
2. Open **Термінали → Перегляд**. On a default `run_camera.py` launch the server identifies eligible participants automatically.
3. Have one consenting participant face the camera in even light, turn slightly to either side, look straight again and wait for **Прохід дозволено**. Step away before the next attempt.
4. Check **Журнал** for a photo, terminal, direction and time. A grant is not proof of physical passage.

## Decision rules

Production enrollment, verification, automatic entry and checkout also require a center–turn–center motion within eight seconds. This predictable gesture cannot guarantee protection against replay. [Test procedure and results (Ukrainian)](recognition-uk.md).

Both PAD models must predict class 1 (live) above the configured threshold (default 0.90). The displayed score is the lower live-class softmax output, not a calibrated probability. Three distinct camera frames must consecutively match the same eligible template and pass PAD. Poor/no-face/uncertain observations reset the sequence. Mismatch and confident spoof classification deny; uncertainty waits within the session timeout and never authorizes access.

Current active user/point, individual/group permission, schedule and expiration are checked again immediately before commanding hardware. Missing weights, failed hashes, disabled PAD and inference errors fail closed. Disabling PAD does not enable face-only unlock. PIN and manual operations are separate API workflows. Automatic lanes require mock hardware.

## Installation and configuration

```powershell
.\.venv\Scripts\python.exe scripts\install_models.py --liveness
.\.venv\Scripts\python.exe scripts\run_camera.py --camera 0
```

PAD files: `MiniFASNetV2.onnx` (crop scale 2.7), `MiniFASNetV1SE.onnx` (scale 4.0). Each model uses context from the original BGR frame, raw float32 pixels, an 80×80 NCHW tensor and three-class output. Models are hash-verified, warmed up and loaded once in the shared engine. No cloud inference or runtime downloads occur.

Environment settings: `FACEPASS_LIVENESS_ENABLED=true`, `FACEPASS_LIVENESS_THRESHOLD=0.90`, `FACEPASS_LIVENESS_LIVE_FRAMES=3`. Migration 003 adds PAD evidence to verification sessions. System settings report actual model availability rather than a hardcoded unavailable label.

## Provenance and limitations

The model family originates from [Minivision Silent-Face-Anti-Spoofing](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing). ONNX exports come from the [yakhyo release](https://github.com/yakhyo/face-anti-spoofing/releases/tag/weights), under Apache-2.0. Release SHA-256 digests/lengths are pinned in `backend/app/vision/assets.py`; license text is in `models/LICENSE-MiniFASNet.txt`.

This is experimental RGB-camera PAD. Camera compression, lighting, screens, print types, masks and training-domain differences can cause false acceptance/rejection. Three frames add temporal confirmation, not depth/IR proof. No spoof-resistance accuracy or certification is claimed for this installation. Validate live/attack samples on the actual installation before relying on a physical lock. Emergency egress remains independent.

Tests cover actual PAD loading/inference, agreement/uncertainty, and controlled mock-door decisions for three-frame unlock, sequence reset, spoof, mismatch and permission revocation. They do not establish a successful unlock against the user's live face; the user must initiate that UI session.
