# Known limitations and readiness

> [Чинна інструкція](uk/operations.md) · [Current guide](en/operations.md) · [Index](README.md)

## Межі прототипу

[Перевірка захисту від фото](recognition-uk.md) охопила 26 відео з роздруківками. Точність за часом доби й захист від повтору відео на екрані залишаються невиміряними.

- У звичайному режимі кілька камер можуть обслуговувати один термінал. У пілоті з явним списком кожній камері потрібен окремий термінал. [Режими запуску](configuration.md).
- Автоматична ідентифікація працює з віртуальними замками. Журнал показує дозволи з фото. Фізичний перетин, кількість людей у приміщенні та синхронізацію кількох ракурсів система не підтверджує.
- Ліміт у 5 000 кодів стосується явного списку учасників. Тривалу одночасну роботу фізичних камер з такою кількістю профілів не перевірено.

## Earlier demo validation

- Windows, Python 3.14, SQLite schema migration, protected FastAPI API, persistent camera configuration.
- Synthetic sources, independent camera failure/reconnect, bounded buffers, shared scheduler, mock door timers.
- Voluntary simulated enrollment, 1:1 simulated comparison, consent revocation, PIN, individual/group/scheduled policy logic.
- Recovery console in real Chrome, desktop/light/mobile, profile/camera/permission/settings workflows.
- CPU/RAM/NVIDIA telemetry, JSON benchmark measurements for 1/2/4/8/16 synthetic cameras.

## Available implementation, not validated with real equipment/models

- YuNet detection, quality assessment, five-landmark SFace alignment and normalized 1:1 embeddings. Local model loading was later verified. Deployment accuracy and thresholds remain unvalidated.
- SFace and both MiniFASNet models executed CUDA convolution kernels on an RTX 4060 with synthetic inputs. YuNet and gallery search use the CPU. End-to-end throughput and recognition accuracy on real camera feeds require separate measurement.
- USB/virtual/RTSP/HTTP/file capture paths. Invalid file isolation was tested; a later USB probe received a frame. Multiple physical cameras and network streams remain unvalidated. Some device drivers may block native capture despite timeouts; threads are daemonized and joined with a six-second bound, but cannot forcibly terminate a stuck native driver. Production capture isolation in subprocesses is a recommended next step.
- ESP32 serial adapter, authenticated protocol and firmware. Software fake-serial MAC/ACK rejection is tested; the firmware compiled in a temporary copy. Flashing, electrical connections and physical operation remain unverified.
- Linux compatibility is designed but not tested.

## Deliberate MVP scope

- Production face unlock now requires two-model MiniFASNet agreement and three consecutive LIVE matches. These experimental RGB models have not been validated against live/attack samples on this installation; no spoof-resistance accuracy or certification is claimed.
- SQLAlchemy/Alembic were unavailable offline. A small parameterized SQLite repository and transactional numbered SQL migrations are implemented instead. This is a documented stack deviation, not an ORM implementation.
- TypeScript checking, Vite build and two React component tests passed in a clean copy. The primary console uses native browser JavaScript and shares the backend API with React.
- Basic same-day UTC schedules, temporary grants and group membership are implemented in API; group/schedule administration is API-first. NFC/QR reader drivers and a public kiosk are not supplied. The single-camera display requires authentication. Claimed-profile checks and PIN remain available via API.
- Fixed-batch-one SFace processing does not benefit from dynamic batching. One shared model session and fair latest-frame scheduling avoid per-camera model copies and backlog.
- Preview grids use self-paced JPEG snapshots to avoid exhausting HTTP/1.1 connections at 16 cameras. Preview FPS is independent and lower than capture; no WebRTC/H.264 delivery, synchronized playback or recording is supplied.
- Benchmarks are five-second smoke measurements, not soak/stability guarantees. Simulated inference results do not establish real biometric latency. At 16 sources the measured p95 simulated end-to-end latency exceeded 500 ms.
- The primary console is in Ukrainian. Light mode and keyboard focus are implemented; no formal accessibility audit was performed.

The full original production-oriented Definition of Done is **not** met: real biometrics/PAD, firmware validation and long-duration load tests remain external validation work. The repository contains a runnable, tested demo MVP, not a certified physical access product.
