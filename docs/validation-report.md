# Validation report — 2026-12-07

> [Чинна інструкція](uk/development.md) · [Current guide](en/development.md) · [Index](README.md)

This historical report covers the earlier UI. See [testing](testing.md) for the current console and test results.

## Face-unlock implementation at the time

Installed and SHA-256 verified MiniFASNetV2/V1SE ONNX models, with actual loading/warmup/inference checks. Two context scales must confidently agree on LIVE, and three consecutive frames must also match the claimed profile before fresh permission/schedule evaluation and unlock. Poor/no-face/unknown observations reset confirmation and never grant. Migration 003 adds PAD score/reason/model and confirmation count, preserving existing users/templates/permissions.

The full backend suite reports **65 passed / 1 skipped**; the skip requires an explicitly consented image fixture. This includes deterministic three-frame mock-door opening, actual PAD model execution, uncertainty/sequence reset, spoof/mismatch/permission denial and all previous API/database/hardware checks. Four Node frontend tests passed. The real production server was restarted at port 8001 with the actual Iriun webcam ONLINE, PAD ready, and existing enrollment/grant preserved. Its configured actuator is mock. No real-user live unlock, spoof-resistance accuracy or physical actuator validation is claimed. See `docs/face-unlock.md` for the UI workflow and experimental model limitations.

## Network-enabled model check

After network access was enabled, the actual YuNet/SFace weights were downloaded, size/SHA-256 verified and successfully warmed up. The backend now reports `vision_ready: true`, `CPUExecutionProvider / YuNet CPU`, no model load error. The real-model blank-frame inference test passed. The full suite reports 49 passed / 1 skipped (no explicitly consented face fixture). An unrelated pytest cache warning was observed. No real face enrollment/accuracy or PAD claim is made. Demo sessions remain synthetic; use `scripts/run_camera.py` for a real USB camera.

## Follow-up: real model integration (earlier blocked attempt)

Added a SHA-256/size-pinned YuNet/SFace installer, local-file import, mandatory runtime integrity verification, full detector/embedding warmup diagnostics, real USB-camera launcher, explicit consented image-pair diagnostic, model-fingerprint templates and migration 002 for face-match/similarity/liveness evidence. Face comparison is recorded independently of access authorization; unknown liveness still denies access. Default demo behavior remains explicitly synthetic.

The model download was attempted and denied by the sandbox with WinError 10013. No YuNet/SFace weights were found in local model caches. **Actual model files are still not installed, and real inference remains unverified.** The new installer/check commands correctly return failure instead of substituting demo results. The updated backend suite reports **48 passed, 2 skipped**; skips explicitly cover actual-model warmup and the missing consented real-face fixture. These are not successful real-model tests. Setup commands: `docs/real-face-verification.md`.

## Implemented and exercised

FastAPI/SQLite backend; versioned transactional migrations; authentication, RBAC and audit; independent camera capture, bounded latest-frame buffering and fair shared inference scheduling; camera configuration/lifecycle API; voluntary synthetic enrollment; encrypted templates; consent revocation and personal-data deletion; claimed-identity verification, PIN, individual/group/scheduled/temporary permissions; access/session events and CSV; live WebSocket telemetry; real CPU/RAM/NVIDIA monitoring; per-point virtual actuators; configurable ESP32 serial adapter; offline browser operations console; deterministic demonstration scenario.

Architecture keeps vision independent from API/hardware. Capture and inference FPS are separate. Demo and production have separate databases/keys; demo cannot issue physical actuator commands. Unknown production liveness denies biometric access. Native SQLite/migrations replace SQLAlchemy/Alembic because those packages were unavailable offline.

## Verification evidence

- **41 backend tests passed**, including DDL/data transaction rollback, concurrent session-start exclusion, group permissions, no-face/multiple-face/blur handling, auth/session/rate/RBAC, camera lifecycle/faults, encryption, revocation/deletion, spoof/unknown/PIN and hardware isolation/MAC validation.
- **3 Node frontend utility/API tests passed**.
- **8 real-browser scenario groups passed** for `/console/`: four JPEG previews, dynamic source management, enrollment/consent, profile and permission management, simulated grant, consent revoke/deletion, every navigation page/settings, light theme and 375px layout. No uncaught JavaScript exceptions were observed.
- WebSocket connection succeeded in the browser after installing cached wsproto. Backend returns `{"status":"ok","mode":"demo"}` from `/health`.
- The standalone `demo/scenario.py` completed against the final running server: enrollment, grant, mismatch denial, spoof rejection, uncertain-liveness denial, camera disconnect and reconnect all returned the expected states.
- Ruff checks passed. React/TypeScript source syntax and internal imports parsed with local esbuild, with dependency imports marked external; this does not establish a successful React build or typecheck.

Browser artifacts are generated under ignored `artifacts/`: `browser-results.json`, `live-cameras-desktop.png`, `live-cameras-light.png`, `live-cameras-mobile.png`. Test temp databases and encryption keys are not committed.

## Measured performance

At 1280×720, short five-second runs sustained mean capture rates around **30 FPS per source** for 1/2/4/8/16 synthetic cameras after fixing Windows timer drift. Four-camera simulated verification p95 was **193.32 ms**, process peak RSS **114.8 MB**. At 16 cameras simulated p95 was **976.96 ms**, peak RSS **241.5 MB**; this exceeded the 500 ms target. No source/scheduler errors occurred in those runs. These figures do not measure real face models, PAD, HTTP delivery or physical camera performance. See `benchmarks/results.json` and `docs/benchmarks.md`.

## Not completed or not validated

Registry networking was denied, so npm dependencies, strict TypeScript checking, React production build and React component tests could not be run. React source and component tests are supplied; the fully working native console provides local operation meanwhile. SQLAlchemy/Alembic were replaced, not claimed as implemented. No actual pretrained weights, validated PAD model, real cameras, physical ESP32, PlatformIO build, Linux execution, biometric accuracy study or long-duration soak test was available. CUDA embedding selection is implemented but untested with weights; installed ONNX Runtime exposes no CUDA provider here.

The full production Definition of Done is not met. The deliverable is a tested local **demo MVP** with explicit production gates, not a deployment-ready biometric lock.

## Run

With dependencies installed: `.\.venv\Scripts\python.exe scripts\run_demo.py`, then `http://127.0.0.1:8000/console/`. Demo administrator: `admin` / `FacePass-Demo-2026!`. Installation, React build, production bootstrap and complete commands are in `README.md`.
