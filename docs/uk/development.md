[bpass](../../README.md) · [English](../en/development.md)

# Розробка та інтеграція

## Архітектура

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

- [Камери](../../backend/app/cameras/) постачають кадри. [Планувальник](../../backend/app/inference/) і [термінали](../../backend/app/verification/turnstile.py) використовують спільний рушій. Відображення кадрів і частота розпізнавання налаштовуються окремо.
- [Рушій](../../backend/app/vision/engine.py) видає спостереження. [Галерея](../../backend/app/verification/gallery.py) шукає особу. [Контролер доступу](../../backend/app/access/controller.py) перевіряє чинні права. [Каса](../../backend/app/api/payments.py) веде власні операції. Індикатор не надає дозволів.
- [FastAPI](../../backend/app/main.py) обслуговує основний інтерфейс із [frontend/offline](../../frontend/offline/). Збірка React у [frontend/src](../../frontend/src/) є окремою. Після збирання й перезапуску сервера вона доступна за `/app/`.

## Контракт API

[OpenAPI JSON](http://127.0.0.1:8001/openapi.json) · [Swagger UI](http://127.0.0.1:8001/docs) · [Routes](../../backend/app/api/routes.py) · [Schemas](../../backend/app/api/schemas.py)

Використовуйте один origin. Для всіх змін, включно з входом і виходом, передавайте `X-FacePass-Client: console`. Зберігайте сесію `facepass_session` у клієнті. Не виводьте cookie в журнал. Ліміт оголошеного розміру тіла запиту становить 65 536 байтів.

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

`GET /health` підтверджує відповідь процесу. Для стенда перевіряйте `ready` та кожну обов’язкову умову. Типове значення `expected_cameras` дорівнює 3. Для трьох входів і каси передайте 4. Для перевірки коштів потрібен учасник з дозволом на оплату й балансом від 35,50 грн.

| Запит | Призначення |
|---|---|
| `GET /api/cameras` · `GET /api/access-points` | Джерела й термінали |
| `POST /api/enrollment` · `GET /api/verification/{session_id}` | Початок і стан реєстрації |
| `GET /api/system/board` · `GET /api/events` | Стан екрана й журнал |
| `GET /api/payments` · `GET /api/payments/balances` | Операції й залишки |
| `POST /api/payments/credit/{member}` | Адміністративне поповнення |
| `POST /api/payments/charge` | Одна спроба списання через камеру |

**Приклад тіла запиту на 35,50 грн**

```json
{
  "operation_id": "a28f6719-bae3-4669-bd00-dbc26409958b",
  "camera_id": "showcase-cam-4",
  "amount": 3550
}
```

Підставте чинний ID каси. Згенеруйте UUID для кожної нової операції. `amount` — ціле число копійок від 1 до 99 999 999. Для повтору того самого запиту після збою збережіть UUID, оператора, камеру й суму. Спочатку звірте чек. Відрізняйте `paid` від `insufficient` навіть за успішного HTTP-статусу. В реальному режимі не передавайте `demo_user`.

Для 401 повторно увійдіть. Для 403 звірте роль, заголовок та origin. Для 409 перевірте поточний стан і `detail`. Для 422 порівняйте тіло запиту зі схемою. Не повторюйте автоматично фінансові операції з новим UUID.

## Перевірка змін

Запускайте тести на тимчасових даних з імітацією пристроїв. Не використовуйте робочу базу. Для додаткового інтерфейсу потрібен Node.js 22+ згідно з інструкціями проєкту.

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

У запиті на злиття вкажіть причину, змінені сценарії, перевірки та пропуски. Для змін інтерфейсу додайте знімки із синтетичними даними. Для змін БД додайте міграцію й перевірте відновлення. Для змін розпізнавання звітуйте про відмови та хибні допуски окремо. Оновлюйте обидві мови разом.
