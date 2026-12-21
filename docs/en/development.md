[bpass](../../README.en.md) · [Українська](../uk/development.md)

# Development and integration

## Architecture

```mermaid
flowchart LR
    A[USB / HTTP / RTSP] --> B[Camera workers]
    B --> C[YuNet + SFace + MiniFASNet]
    C --> D[Verification / Gallery]
    D --> E[Access controller]
    D --> F[Checkout]
    E --> G[(SQLite)]
    F --> G
    E --> H[Virtual lock]
    H --> I[ESP32 LEDs]
    F --> I
    J[Web console] <--> K[FastAPI]
    K --> D
    K --> F
    K --> G
```

- [Camera workers](../../backend/app/cameras/) supply frames. The [scheduler](../../backend/app/inference/) and [lanes](../../backend/app/verification/turnstile.py) share the vision engine. Preview and recognition run at separate rates.
- The [engine](../../backend/app/vision/engine.py) produces observations. The [gallery](../../backend/app/verification/gallery.py) matches identities. The [access controller](../../backend/app/access/controller.py) checks current permissions. [Checkout](../../backend/app/api/payments.py) records its own transactions. Indicators cannot authorize entry.
- [FastAPI](../../backend/app/main.py) serves the main interface from [frontend/offline](../../frontend/offline/). The [React source](../../frontend/src/) is separate. Build and restart the server to use `/app/`.

## API contract

[OpenAPI JSON](http://127.0.0.1:8001/openapi.json) · [Swagger UI](http://127.0.0.1:8001/docs) · [Routes](../../backend/app/api/routes.py) · [Schemas](../../backend/app/api/schemas.py)

Use the same origin. Send `X-FacePass-Client: console` for all mutations including login and logout. Retain the `facepass_session` cookie in the client. Keep it out of logs. The declared request body limit is 65,536 bytes.

```powershell
$base = 'http://127.0.0.1:8001'
$headers = @{ 'X-FacePass-Client' = 'console' }
$login = Get-Credential -UserName 'admin' -Message 'bpass'
$payload = @{ identifier = $login.UserName; password = $login.GetNetworkCredential().Password } | ConvertTo-Json
try {
    Invoke-RestMethod "$base/api/auth/login" -Method Post -Headers $headers -ContentType 'application/json' -Body ([Text.Encoding]::UTF8.GetBytes($payload)) -SessionVariable bp
    Invoke-RestMethod "$base/api/system" -WebSession $bp
    $report = Invoke-RestMethod "$base/api/system/readiness?expected_cameras=4&require_led=true" -WebSession $bp
    $report.checks | Where-Object { -not $_.ok } | Format-Table id,required,detail
} finally {
    if ($bp) { Invoke-RestMethod "$base/api/auth/logout" -Method Post -Headers $headers -WebSession $bp }
    Remove-Variable payload,login,bp -ErrorAction SilentlyContinue
}
```

`GET /health` confirms process availability. For rehearsal inspect `ready` and every required check. The default `expected_cameras` is 3. Pass 4 for three entrances and checkout. The balance check expects an eligible participant with at least UAH 35.50.

| Request | Purpose |
|---|---|
| `GET /api/cameras` · `GET /api/access-points` | Sources and terminals |
| `POST /api/enrollment` · `GET /api/verification/{session_id}` | Start and monitor enrollment |
| `GET /api/system/board` · `GET /api/events` | Board snapshot and event log |
| `GET /api/payments` · `GET /api/payments/balances` | Receipts and balances |
| `POST /api/payments/credit/{member}` | Administrator credit |
| `POST /api/payments/charge` | One camera-based charge attempt |

**Example body for a UAH 35.50 charge**

```json
{
  "operation_id": "a28f6719-bae3-4669-bd00-dbc26409958b",
  "camera_id": "showcase-cam-4",
  "amount": 3550
}
```

Substitute the actual checkout ID. Generate a UUID per new operation. `amount` is an integer from 1 to 99,999,999 kopecks. For a retry after interruption, preserve the UUID, actor, camera and amount. Reconcile the receipt first. Distinguish `paid` from `insufficient` even on HTTP success. Omit `demo_user` in real mode.

For 401 sign in again. For 403 check role, header and origin. For 409 inspect current state and `detail`. For 422 compare the payload with the schema. Never automatically retry balance mutations with a fresh UUID.

## Validate changes

Run tests on disposable data with simulated devices. Keep the live workspace out of tests. The optional interface uses Node.js 22+ per project guidance.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m ruff check backend scripts demo benchmarks
.\.venv\Scripts\python.exe scripts\test.py
git diff --check
```

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run test:components
npm.cmd --prefix frontend run build
```

In a pull request include motivation, affected workflows, checks and skips. For UI changes include synthetic-data screenshots. For database changes include a migration and verify recovery. For recognition changes report false rejects and false accepts independently. Keep both language versions in sync.
