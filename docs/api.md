# API reference

The running backend publishes the complete schema at `/openapi.json` and Swagger UI at `/docs`. All operational endpoints require a session cookie; GET `/health` is public. Every mutation, including login, requires `X-FacePass-Client: console`. Cross-origin mutations and WebSocket origins are rejected.

```powershell
$headers = @{ 'X-FacePass-Client' = 'console' }
$body = @{ identifier = 'admin'; password = 'FacePass-Demo-2026!' } | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/api/auth/login -Method Post -Headers $headers -ContentType application/json -Body $body -SessionVariable session
Invoke-RestMethod http://127.0.0.1:8000/api/cameras -WebSession $session
```

| Group | Operations | Role |
|---|---|---|
| `/api/auth` | login, me, logout | Console accounts |
| `/api/cameras` | list/create; PUT/DELETE `/{id}`; POST `/{id}/start`, `stop`, `reconnect`, `probe` | Read: viewer; lifecycle: operator; configuration: admin |
| `/api/cameras/{id}/snapshot` | Current JPEG; 503 without a frame | Viewer |
| `/api/cameras/{id}/stream` | Shared-encode MJPEG, max 10 FPS | Viewer |
| `/api/users` | Search/role filter, create, edit, delete personal data | Read: viewer; write: admin |
| `/api/roles`, `/api/groups` | Fixed console roles; group list/create and membership PUT/DELETE | Read: viewer; groups write: admin |
| `/api/access-points`, `/api/access-zones` | Read/create; point edit; POST `/{id}/unlock` audited override | Read: viewer; write: admin |
| `/api/permissions`, `/api/schedules` | List/create, permission DELETE | Read: viewer; write: admin |
| `/api/enrollment` | POST user_id/camera_id/consent; DELETE `/{user_id}` revokes consent/template | Operator |
| `/api/verification` | POST claimed identifier/camera/method; GET `/{session_id}` | Operator |
| `/api/events` | Date/camera/point/result filters, page/limit; `/export` CSV capped at 10,000 rows | Read: viewer; export: operator |
| `/api/statistics`, `/api/system` | Aggregates, live hardware and process metrics | Viewer |
| `/api/settings`, `/api/system/audit` | Retention configuration, audit list | Admin |
| `/api/hardware` | Door states; PUT `/{point_id}` selects mock/serial | Read: viewer; write: admin |
| `/api/demo/cameras/{id}/{disconnect,reconnect}` | Synthetic fault injection; unavailable in production | Operator |

Enrollment requires JSON `{ "user_id":"demo-1", "camera_id":"cam-01", "consent":true }`. Poll returned session ID until `finished_at` is set. Successful enrollment terminates as `STANDBY` with reason `Enrollment complete`; it never opens the door.

Verification example: `{ "identifier":"FP-1001", "camera_id":"cam-01", "method":"face", "demo_result":"match" }`. Demo outcomes: `match`, `mismatch`, `spoof`, `uncertain`. Production does not consume `demo_result`. PIN uses `method:"pin"` and `pin:"123451"` in the demo. An NFC/QR identifier is a claim, not proof of identity; verification is still required.

Face sessions expose `face_match`, cosine `similarity`, `liveness`, exact `model_id`, quality and detection confidence independently of the final access state. A face match does not authorize access when liveness is UNKNOWN/SPOOF. `/api/system` includes a `vision` readiness object with provider, hashes, warmup time and load errors; missing weights report provider UNAVAILABLE rather than implying that inference is running.

Migration 003 adds `liveness_score`, `liveness_reason`, `liveness_model` and `consecutive_live`. Production requires the configured number of consecutive matching LIVE observations (default three). UNKNOWN observations keep the session pending for a clearer frame within its timeout and reset the count. `/api/system.liveness` is now a readiness object (`available`, `provider`, `model_id`, `threshold`, `error`) for the installed MiniFASNet ensemble.

WebSocket `/api/ws` shares the session cookie and emits `{type,data}` messages: `telemetry`, `verification`, `access_event`, `heartbeat`. Telemetry contains camera/hardware status, resources and active session count. Each subscriber has a bounded 64-message queue; old messages drop under backpressure. Reconnect and refresh REST snapshots after connection loss. Session expiry is checked throughout connections.
