# Face-based door unlock

bpass uses YuNet/SFace and a local two-model MiniFASNet presentation-attack detection (PAD) ensemble for real face-based unlock. The currently configured controller is **mock**: the UI door changes state; no physical relay is connected.

## Test with your enrolled profile

Open `http://127.0.0.1:8001/console/` and log in with your existing administrator account.

1. **Permissions → Grant access:** select your enrolled member profile and **Local webcam entrance**. Keep an existing valid grant if already configured.
2. **Live Cameras → Start verification:** select your profile, **Local USB webcam** and the **Face** method.
3. Face the camera with even lighting; keep your whole face visible and be the only person in view.
4. Watch face match, cosine similarity, liveness, PAD score and consecutive LIVE count.
5. Three consecutive eligible frames trigger a fresh permissions check and an unlock command.
6. **Access Points / Hardware:** expect `UNLOCKED`, then automatic `LOCKED`. **Events** records `ACCESS_GRANTED`, method `face`.

You can edit the point's unlock duration to up to 10 seconds for easier observation. Existing enrolled SFace templates remain compatible; this upgrade does not require re-enrollment or delete user data.

## Decision rules

Both PAD models must predict class 1 (live) above the configured threshold (default 0.90). The displayed score is the lower live-class softmax output, not a calibrated probability. Three distinct camera frames must consecutively match the claimed user's template and pass PAD. Poor/no-face/uncertain observations reset the sequence. Mismatch and confident spoof classification deny; uncertainty waits within the session timeout and never authorizes access.

Current active user/point, individual/group permission, schedule and expiration are checked again immediately before commanding hardware. Missing weights, failed hashes, disabled PAD and inference errors fail closed. Disabling PAD does not enable face-only unlock. PIN/manual alternatives remain available. Physical hardware requires a separately configured ESP32 controller.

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
