[bpass](../../README.en.md) · [Українська](../uk/configuration.md)

# Configuration reference

[Setup](setup.md) · [Config definition](../../backend/app/core/config.py) · [Model manifest](../../backend/app/vision/assets.py)

Prefix every name in these tables with `FACEPASS_`. For example, set `DEVICE` with `$env:FACEPASS_DEVICE = 'cpu'` in PowerShell. Settings apply to new child processes of this shell. Close it after use.

Explicit `Config` arguments take precedence over process variables, then `.env` and defaults. Launchers may themselves set process variables. `run_showcase.py` skips `.env`. Check the [actual launcher](../../scripts/run_showcase.py), especially `classic_checks` and the data directory.

## Server and data

| Variable | Default | Purpose |
|---|---|---|
| `MODE` | `demo` | `production` loads real models |
| `DATA_DIR` | `data` | Parent directory. The mode name is appended automatically |
| `ADMIN_PASSWORD` | — | Initial password of at least 12 characters. Prefer the interactive prompt |
| `SECURE_COOKIE` | `false` | Restrict cookie transmission to secure connections |
| `SESSION_MINUTES` | 60 | 1–1440 minutes |
| `RETENTION_DAYS` | 30 | 1–3650 days. A stored database setting overrides this value |
| `MAX_CAMERAS` | 16 | 1–64. The configuration limit does not guarantee throughput |

## Models and verification

| Variable | Default | Purpose |
|---|---|---|
| `DEVICE` | `auto` | `cpu`, `cuda` or automatic selection |
| `CUDA_DLL_DIR` | — | Trusted library directory |
| `CLASSIC_CHECKS` | `false` | `true` selects [simplified checks](recognition.md) |
| `LIVENESS_ENABLED` | `true` | If disabled, automatic biometric checks cannot obtain LIVE |
| `LIVENESS_THRESHOLD` | 0.90 | Per-model threshold, range 0.8–0.999 |
| `LIVENESS_LIVE_FRAMES` | 3 | 2–10, strict mode requires at least 5 |
| `SIMILARITY_THRESHOLD` | 0.45 | Claimed-profile match threshold |
| `TURNSTILE_THRESHOLD` | 0.60 | Gallery uses the larger of the two similarity thresholds |
| `TURNSTILE_MARGIN` | 0.08 | Minimum lead over the runner-up |

| Asset | Default path |
|---|---|
| `DETECTOR` | `models/face_detection_yunet_2023mar.onnx` |
| `RECOGNIZER` | `models/face_recognition_sface_2021dec.onnx` |
| `LIVENESS_V2` | `models/MiniFASNetV2.onnx` |
| `LIVENESS_V1SE` | `models/MiniFASNetV1SE.onnx` |

## Terminals and indicators

Use JSON arrays of strings for lists. For example, `$env:FACEPASS_LED_POINTS = '["front","side","exit"]'`. Use existing unique names or IDs.

| Variable | Default | Purpose |
|---|---|---|
| `PROTOTYPE` | `false` | Automatic lane discovery. Normal `run_camera.py` startup enables this unless explicitly set in the process |
| `TURNSTILE_USERS` | `[]` | Up to 5,000 participant identifiers |
| `TURNSTILE_FILE` | — | Nonempty UTF-8 file, one identifier per line, replaces the list |
| `TURNSTILE_CAMERAS` | `["webcam-local"]` | Fixed lanes. Use one camera per terminal |
| `LED_PORT` | — | `auto` or explicit port such as `COM3` |
| `LED_POINTS` | `[]` | Terminal order. Use at most three on this board |
| `LED_CHECKOUT_CAMERA` | — | Checkout camera ID for explicit mapping |

Automatic LED mapping requires `LED_PORT=auto`, empty `LED_POINTS` and no `LED_CHECKOUT_CAMERA`. Disable `PROTOTYPE` when using a fixed participant list to prevent automatic selection from expanding eligibility.
