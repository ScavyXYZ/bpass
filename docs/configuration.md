# Configuration

> [Чинна інструкція](uk/configuration.md) · [Current guide](en/configuration.md) · [Index](README.md)
>
> Стенд / Showcase · 3 входи / entrances + 1 каса / checkout · `classic_checks=True` · [режими / modes](en/recognition.md)

Pydantic Settings reads `.env` and `FACEPASS_*` environment variables. Paths are relative to the repository when using the launcher. Production and demo have separate SQLite files and encryption keys.

## Режими автоматичного проходу

Звичайний запуск `scripts/run_camera.py` без `--lane`, `--turnstile` та `--turnstile-file` встановлює `FACEPASS_PROTOTYPE=true`, якщо змінну ще не задано в середовищі процесу. У цьому режимі сервер враховує активні профілі зі згодою, сумісним шаблоном та ознакою `hands_free` або належністю до явного списку. Доступ до термінала перевіряється окремо. Кілька камер можуть мати спільний термінал. [Інструкція оператора](console.md).

Для пілота з фіксованим списком зупиніть звичайний процес, перевірте, що `FACEPASS_PROTOTYPE` вимкнено, й виберіть одну з команд. Замініть приклади кодами вже зареєстрованих учасників, які дали згоду.

```powershell
.\.venv\Scripts\python.exe scripts\run_camera.py --turnstile FP-1001 FP-1002
```

```powershell
.\.venv\Scripts\python.exe scripts\run_camera.py --turnstile-file .\participants.txt --lane webcam-local --lane "Вихідна"
```

Файл UTF-8 містить по одному коду на рядок. Зберігайте його поза Git. Повторіть `--lane` для кожної камери за назвою або ID. Без цього параметра типовий вибір — `webcam-local`. Кожній вибраній камері потрібен окремий активний термінал із віртуальним замком. Зміни файлу набувають чинності після перезапуску. Для відкликання прямого дозволу змініть профіль у консолі.

| Змінна | Типове значення | Призначення |
| --- | --- | --- |
| `FACEPASS_CLASSIC_CHECKS` | `false` у Config | Спрощені перевірки. На стенді `run_showcase.py` задає `true` |
| `FACEPASS_PROTOTYPE` | `false` у Config | Автоматичне підключення камер у режимі реальних моделей |
| `FACEPASS_TURNSTILE_USERS` | `[]` | JSON-масив до 5 000 кодів |
| `FACEPASS_TURNSTILE_FILE` | відсутній | Файл замінює масив кодів під час запуску |
| `FACEPASS_TURNSTILE_CAMERAS` | `["webcam-local"]` | JSON-масив назв або ID для фіксованого списку |
| `FACEPASS_TURNSTILE_THRESHOLD` | `0.60` | Мінімальна подібність кандидата в пошуку 1:N |
| `FACEPASS_TURNSTILE_MARGIN` | `0.08` | Мінімальна різниця між двома найкращими результатами |

Ліміт списку не визначає швидкодії. Команда `.\.venv\Scripts\python.exe benchmarks\gallery_5000.py` вимірює пошук серед готових векторів та перевірку версії бази. Вона не вимірює час від отримання відеокадру до рішення.

## Обчислення на GPU

Параметр `--device` у `run_camera.py` має пріоритет над `FACEPASS_DEVICE`. [Встановлення залежностей](installation.md).

| Режим | Поведінка |
| --- | --- |
| `auto` | Типовий режим. Пробує CUDA, якщо вона доступна. Під час ініціалізації кожної моделі можливий перехід на CPU. |
| `cuda` | Вимагає CUDA для SFace та обох MiniFASNet. Якщо модель не завантажилася на GPU, перевірка запуску завершується з помилкою. |
| `cpu` | Використовує CPU без завантаження бібліотек CUDA. |

`FACEPASS_CUDA_DLL_DIR` задає необов’язковий шлях до бібліотек. Перевірте `vision.requested_device`, `inference_provider` і `liveness.provider` у відповіді `GET /api/system`. Підготовка кадру, YuNet і пошук у галереї виконуються на CPU.

## Server settings

| Variable | Default | Purpose |
|---|---|---|
| `FACEPASS_MODE` | `demo` | `demo` or `production`; launcher flag overrides |
| `FACEPASS_DATA_DIR` | `data` | Parent of mode-specific private directories |
| `FACEPASS_ADMIN_PASSWORD` | absent | Initial production administrator password, 12+ characters |
| `FACEPASS_SECURE_COOKIE` | `false` | Set true behind local HTTPS |
| `FACEPASS_SESSION_MINUTES` | `60` | Absolute login lifetime; 1–1440 |
| `FACEPASS_RETENTION_DAYS` | `30` | Initial event retention; 1–3650 |
| `FACEPASS_MAX_CAMERAS` | `16` | Hard configuration limit; 1–64 |
| `FACEPASS_LED_CHECKOUT_CAMERA` | absent | Checkout camera ID; channel 5 stays red while online, turns green for 3 seconds after payment or blinks red for 2 seconds after failure. Needs classic ESP32 and at most 4 terminal LED channels. |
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

UTC schedules support weekdays `0` (Monday) through `6` and same-day minute ranges. Use two schedules for an overnight interval. Permission dates require timezone offsets. The passage log displays browser-local time and filters by direction and terminal.

Retention can be changed through `PUT /api/settings`; the task runs approximately once per minute. Deleting expired access events also removes their passage photos. Changing mode or model paths requires restart. Hardware serial ports/keys are set through the protected hardware API and encrypted at rest.
