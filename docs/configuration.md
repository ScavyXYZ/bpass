# Configuration

Pydantic Settings reads `.env` and `FACEPASS_*` environment variables. Paths are relative to the repository when using the launcher. Production and demo have separate SQLite files and encryption keys.

| Variable | Default | Purpose |
|---|---|---|
| `FACEPASS_MODE` | `demo` | `demo` or `production`; launcher flag overrides |
| `FACEPASS_DATA_DIR` | `data` | Parent of mode-specific private directories |
| `FACEPASS_ADMIN_PASSWORD` | absent | Initial production administrator password, 12+ characters |
| `FACEPASS_SECURE_COOKIE` | `false` | Set true behind local HTTPS |
| `FACEPASS_SESSION_MINUTES` | `60` | Absolute login lifetime; 1–1440 |
| `FACEPASS_RETENTION_DAYS` | `30` | Initial event retention; 1–3650 |
| `FACEPASS_MAX_CAMERAS` | `16` | Hard configuration limit; 1–64 |
| `FACEPASS_SIMILARITY_THRESHOLD` | `0.45` | SFace cosine threshold; requires local validation |
| `FACEPASS_DETECTOR` | `models/face_detection_yunet_2023mar.onnx` | Local detection model |
| `FACEPASS_RECOGNIZER` | `models/face_recognition_sface_2021dec.onnx` | Local embedding model |
| `FACEPASS_LIVENESS_ENABLED` | `true` | Enable two-model PAD; false keeps face unlock blocked |
| `FACEPASS_LIVENESS_V2` | `models/MiniFASNetV2.onnx` | Pinned scale-2.7 model |
| `FACEPASS_LIVENESS_V1SE` | `models/MiniFASNetV1SE.onnx` | Pinned scale-4.0 model |
| `FACEPASS_LIVENESS_THRESHOLD` | `0.90` | Minimum live score required from both models |
| `FACEPASS_LIVENESS_LIVE_FRAMES` | `3` | Consecutive eligible live face matches before authorization |

Camera settings persist in SQLite: ID, name, type, encrypted source, width/height, capture/inference FPS, access point, enabled, priority and reconnect delay. Device indices for USB/virtual cameras are nonnegative integers. File sources loop at EOF. RTSP/HTTP addresses must match the declared protocol. Camera source values are redacted in API reads; send `[configured]` on edit to retain an existing address without revealing it. Changing source type requires a new source address.

Capture FPS is bounded to 30; requested inference FPS to 15. Priority weights the scheduling cadence; cyclic visitation prevents starvation. Preview snapshots aim at roughly 10 FPS independently of capture and inference. Browser request scheduling and JPEG encoding may reduce actual preview FPS. MJPEG is also available as a dedicated endpoint for single-camera clients.

UTC schedules support weekdays `0` (Monday) through `6` and same-day minute ranges. Use two schedules for an overnight interval. Permission dates require timezone offsets. UI date filters are interpreted in the browser's local timezone and converted to UTC.

Retention can be changed through Settings or `PUT /api/settings`; the task runs approximately once per minute. Changing mode or model paths requires restart. Hardware serial ports/keys are set through the protected hardware API and encrypted at rest.
