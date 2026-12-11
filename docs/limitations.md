# Known limitations and readiness

## Verified here

- Windows, Python 3.14, SQLite schema migration, protected FastAPI API, persistent camera configuration.
- Synthetic sources, independent camera failure/reconnect, bounded buffers, shared scheduler, mock door timers.
- Voluntary simulated enrollment, 1:1 simulated comparison, consent revocation, PIN, individual/group/scheduled policy logic.
- Recovery console in real Chrome, desktop/light/mobile, profile/camera/permission/settings workflows.
- CPU/RAM/NVIDIA telemetry, JSON benchmark measurements for 1/2/4/8/16 synthetic cameras.

## Available implementation, not validated with real equipment/models

- YuNet detection, quality assessment, five-landmark SFace alignment and normalized 1:1 embeddings. Model files were unavailable; no real-face accuracy or threshold validation was performed.
- Optional ONNX Runtime CUDA embedding provider; this environment exposes CPU/Azure providers only. Installed PyTorch can see the RTX 4060, but PyTorch is not used by the inference pipeline. GPU telemetry availability does not imply GPU inference.
- USB/virtual/RTSP/HTTP/file capture paths. Invalid file isolation was tested; real cameras/streams were not available. Some device drivers may block native capture despite timeouts; threads are daemonized and joined with a six-second bound, but cannot forcibly terminate a stuck native driver. Production capture isolation in subprocesses is a recommended next step.
- ESP32 serial adapter, authenticated protocol and firmware. Software fake-serial MAC/ACK rejection is tested; firmware has not been compiled/flashed and electrical connections have not been validated.
- Linux compatibility is designed but not tested.

## Deliberate MVP scope

- Production face unlock now requires two-model MiniFASNet agreement and three consecutive LIVE matches. These experimental RGB models have not been validated against live/attack samples on this installation; no spoof-resistance accuracy or certification is claimed.
- SQLAlchemy/Alembic were unavailable offline. A small parameterized SQLite repository and transactional numbered SQL migrations are implemented instead. This is a documented stack deviation, not an ORM implementation.
- React/strict TypeScript/TanStack Query/Recharts/Lucide source exists; npm registry access was denied. Its imports/JSX were syntax-parsed with local esbuild, but dependency resolution, TypeScript typechecking, React component tests and production build were not executed. The operational fallback is native browser JavaScript with semantic HTML/CSS; both consoles share API and styles. No shadcn/Tailwind dependency is required.
- Basic same-day UTC schedules, temporary grants and group membership are implemented in API; group/schedule administration is API-first. NFC/QR reader drivers and a public kiosk are not supplied. Profile selection/PIN fulfill the alternative initiation/authentication path.
- Fixed-batch-one SFace processing does not benefit from dynamic batching. One shared model session and fair latest-frame scheduling avoid per-camera model copies and backlog.
- Preview grids use self-paced JPEG snapshots to avoid exhausting HTTP/1.1 connections at 16 cameras. Preview FPS is independent and lower than capture; no WebRTC/H.264 delivery, synchronized playback or recording is supplied.
- Benchmarks are five-second smoke measurements, not soak/stability guarantees. Simulated inference results do not establish real biometric latency. At 16 sources the measured p95 simulated end-to-end latency exceeded 500 ms.
- UI language is English. Light mode and keyboard focus are implemented; no formal accessibility audit was performed.

The full original production-oriented Definition of Done is **not** met: real biometrics/PAD, React build verification, firmware validation and long-duration load tests remain external validation work. The repository contains a runnable, tested demo MVP, not a certified physical access product.
