# API reference

> [Чинна інструкція](uk/development.md) · [Current guide](en/development.md) · [Index](README.md)
>
> Стенд / Showcase · 3 входи / entrances + 1 каса / checkout · `classic_checks=True` · [режими / modes](en/recognition.md)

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
| `/api/cameras/{id}/terminal` | GET one JPEG with `X-Lane-State` and `X-Lane-Box` (JSON `[x,y,width,height]` or `null`). HTTP 503 for missing or stale video | Viewer |
| `/api/passage-terminals` | GET filter choices including deleted terminals with retained passages | Operator |
| `/api/passages` | GET `?point=ID&direction=in&page=1`. Omit filters for all directions and terminals. Returns `items` newest first (25 per page) and `more` | Operator |
| `/api/passages/{event_id}/photo` | GET JPEG for a retained grant | Operator |
| `/api/system/board` | GET three terminal slots with mask 10111 (otherwise four), checkout, LED commands, controller connection and ten recent outcomes. Read-only, no balances or video payloads | Operator |
| `/api/cameras/preview` | POST a camera configuration for up to 10 seconds of temporary preview without enrollment, recognition or database changes | Admin |
| `/api/cameras/devices` | GET Windows DirectShow device names and indices without starting capture | Admin |
| `/api/users` | Search/role filter, create, edit, delete personal data. Omitting `identifier` on POST generates a unique six-digit code returned with `id`. Omitting it on PUT keeps the current code. | Read: viewer; write: admin |
| `/api/roles`, `/api/groups` | Fixed console roles; group list/create and membership PUT/DELETE | Read: viewer; groups write: admin |
| `/api/access-points`, `/api/access-zones` | Read/create; bidirectional point edit, DELETE `/api/access-points/{id}`; POST `/{id}/unlock` audited override | Read: viewer; write: admin |
| `/api/permissions`, `/api/schedules` | List/create, permission DELETE | Read: viewer; write: admin |
| `/api/enrollment` | POST user_id/camera_id/consent; DELETE `/{user_id}` revokes consent/template | Operator |
| `/api/verification` | POST claimed identifier/camera/method; GET `/{session_id}` | Operator |
| `/api/events` | Date/camera/point/result filters, page/limit; `/export` CSV capped at 10,000 rows | Read: viewer; export: operator |
| `/api/statistics`, `/api/system` | Aggregates, live hardware and process metrics | Viewer |
| `/api/settings`, `/api/system/audit` | Retention configuration, audit list | Admin |
| `/api/hardware` | Door states; PUT `/{point_id}` selects mock/serial | Read: viewer; write: admin |
| `/api/demo/cameras/{id}/{disconnect,reconnect}` | Synthetic fault injection; unavailable in production | Operator |

## Prototype console

When creating or updating a member, `terminal_ids` sets the direct unrestricted terminal grants. Terminal deletion detaches cameras and preserves historical passage photos. Member deletion removes that member’s passage records and photos. The passage log contains grants with photos. Use `/api/events` for broader event history.

With explicit consent to hands-free recognition and passage photos the console sends `"hands_free": true` in the enrollment request. Poll `GET /api/verification/{session_id}` or cancel with `POST /api/enrollment/{session_id}/cancel`. The automatic lane runs on the server independently of open browser tabs.

Enrollment requires JSON `{ "user_id":"demo-1", "camera_id":"cam-01", "consent":true }`. Poll returned session ID until `finished_at` is set. Successful enrollment terminates as `STANDBY` with reason `Enrollment complete`; it never opens the door.

When creating or editing a terminal, send `camera_ids` with the complete list of entrance cameras. Omitting this field on edit keeps existing links. An empty array detaches all cameras. Detach a camera from its previous terminal before assigning it elsewhere. Busy, checkout and already assigned cameras cannot be newly linked (HTTP 409).

Only enrollment requires a center–turn–center gesture. Entry, checkout and verification use passive PAD. See the [decision rules](face-unlock.md).

Verification example: `{ "identifier":"FP-1001", "camera_id":"cam-01", "method":"face", "demo_result":"match" }`. Demo outcomes: `match`, `mismatch`, `spoof`, `uncertain`. Production does not consume `demo_result`. PIN uses `method:"pin"` and `pin:"123451"` in the demo. An NFC/QR identifier is a claim, not proof of identity; verification is still required.

Face sessions expose `face_match`, cosine `similarity`, `liveness`, exact `model_id`, quality and detection confidence independently of the final access state. A face match does not authorize access when liveness is UNKNOWN/SPOOF. `/api/system` includes a `vision` readiness object with provider, hashes, warmup time and load errors; missing weights report provider UNAVAILABLE rather than implying that inference is running.

Migration 003 adds `liveness_score`, `liveness_reason`, `liveness_model` and `consecutive_live`. Production requires at least five distinct matching LIVE observations (or more if configured), with [passive score and duration checks](face-unlock.md). UNKNOWN observations keep the session pending for a clearer frame within its timeout and reset the count. `/api/system.liveness` is now a readiness object (`available`, `provider`, `model_id`, `threshold`, `error`) for the installed MiniFASNet ensemble.

WebSocket `/api/ws` shares the session cookie and emits `{type,data}` messages: `telemetry`, `verification`, `access_event`, `heartbeat`. Telemetry contains camera/hardware status, resources and active session count. Each subscriber has a bounded 64-message queue; old messages drop under backpressure. Reconnect and refresh REST snapshots after connection loss. Session expiry is checked throughout connections.

## [Internal balance and checkout](payments.md)

Use `checkout: true` with `access_point_id: null` for a dedicated camera. Member opt-in uses `face_pay: true`. Each request uses an integer `amount` in kopiykas and a unique UUID `operation_id`. Reuse that UUID only when retrying the same operation. The ledger serializes the balance check and receipt insertion in a single write transaction.

| Method and route | Role | Purpose |
| --- | --- | --- |
| `GET /api/payments/balances` | Operator | Member IDs, balances and payment opt-in |
| `POST /api/payments/credit/{member}` | Administrator | Credit the specified profile |
| `POST /api/payments/charge` | Operator | Include `camera_id`. The server identifies the buyer. Only demo accepts `demo_user` for synthetic input. |
| `GET /api/payments` | Operator | Latest 50 entries, newest first |

Inspect `kind` on the receipt. Only `paid` means a successful purchase. `insufficient` records an unchanged balance. Credits use `credit`. Unsuccessful face recognition creates no financial entry.

## Перевірка демонстраційного стенда

`GET /api/system/readiness?expected_cameras=3&require_led=false` доступний адміністратору й оператору.
`expected_cameras` — від 1 до 64; `require_led=true` вимагає контролер навіть без налаштованого порту.
Заданий LED-порт також робить контролер обов’язковим. Відповідь 200 містить `ready`, `mode`,
`checked_at` (Unix time) та `checks` із полями `id`, `label`, `ok`, `detail`, `required`.
`ready=false` означає, що хоча б одна обов’язкова перевірка не пройшла.
Перевірка лише читає стан і галереї: не реєструє людей, не списує баланс і не відкриває замки.
Фізична працездатність і точність біометрії перевіряються окремо.
