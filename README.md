# bpass — Biometric Pass

Локальна система контролю доступу з перевіркою вибраного профілю (1:1) та пілотним режимом автоматичного проходу (1:N).

## Турнікет без картки

Спочатку запустіть звичайний режим USB-камери за інструкцією нижче. Зареєструйте обличчя в Enrollment і надайте дозвіл на Local webcam entrance у Permissions. У Users знайдіть поле Identifier. Зупиніть сервер через Ctrl+C. Запустіть його з ідентифікаторами учасників, які погодилися на автоматичне розпізнавання. Замініть приклади власними значеннями.

```powershell
.\.venv\Scripts\python.exe scripts\run_camera.py --turnstile FP-1001 FP-1002
```

Для одного учасника вкажіть один ідентифікатор. Список задається під час запуску. Без прапорця й без змінної FACEPASS_TURNSTILE_USERS працює стандартна ручна перевірка. Команда --check окремо перевіряє лише моделі.

У [консолі](http://127.0.0.1:8001/console/) відкрийте Live Cameras. Людина підходить одна, дивиться в камеру й чекає на ACCESS_GRANTED. Вибирати профіль чи натискати Start verification не потрібно. NOT_RECOGNIZED означає, що немає однозначного збігу. Рішення для розпізнаних профілів видно в Events. Після рішення зачекайте на закриття віртуального замка й залиште кадр порожнім щонайменше на секунду.

## Екран термінала

Увійдіть у /console/ та відкрийте Live Cameras → Термінал на картці потрібної камери. Натисніть значок динаміка для звуку й розгорніть сторінку на весь екран. Для окремого дисплея використовуйте обліковий запис із роллю viewer. Після завершення сесії знадобиться повторний вхід. Екран лише показує стан проходу, автоматичний режим запускається на сервері.

## Кілька турнікетів і до 5 000 учасників

У консолі створіть окрему точку доступу для кожного проходу. У Live Cameras → Add camera вкажіть унікальну назву, точку й джерело. Для USB виберіть usb та індекс пристрою. Для IP виберіть rtsp або http і введіть адресу відеопотоку, наприклад RTSP чи HTTP MJPEG. Паролі камер вводьте тільки в налаштуваннях камери. Для кожної точки окремо призначте дозволи. Усі ввімкнені камери підключаються під час запуску, тож вимкніть невикористані.

Збережіть у participants.txt до 5 000 ідентифікаторів учасників зі згодою, по одному на рядок у UTF-8. Файл читається під час запуску. Після зміни файлу перезапустіть процес. Для негайного відкликання доступу змініть дозвіл або відкличте згоду в консолі.

```powershell
.\.venv\Scripts\python.exe scripts\run_camera.py --turnstile-file .\participants.txt --lane webcam-local --lane "Вхід IP"
```

Повторіть --lane для кожної камери за назвою або ID. Без параметра використовується webcam-local. Для одного IP-входу залиште тільки --lane "Вхід IP". Пілот підтримує по одній камері на кожну окрему точку з віртуальним замком. Ручна перевірка тимчасово зупиняє автоматичну на відповідній камері.

Камери спільно використовують матрицю нормалізованих шаблонів у пам’яті. Перед пошуком перевіряється версія бази. Зміни профілів, шаблонів і згод спричиняють оновлення матриці. Права перевіряються окремо перед відкриттям. Три послідовні кадри мають пройти перевірку живості й дати того самого кандидата. Початковий поріг 0,60 і відрив від другого кандидата 0,08 потребують калібрування на місці.

Синтетичний тест пошуку запускається командою `.\.venv\Scripts\python.exe benchmarks\gallery_5000.py`. Він вимірює пошук за готовими векторами, включно з перевіркою версії SQLite. Затримку відеопотоку, точність і пропускну здатність реальних турнікетів потрібно виміряти окремо.

**Стан проєкту.** Для перевірки за обличчям використовуються YuNet, SFace і дві моделі MiniFASNet. Стандартна конфігурація керує віртуальним замком. [Як перевірити допуск](docs/face-unlock.md).

## Швидкий запуск — Windows PowerShell

Python 3.12+ (перевірено 3.14), Node.js 22+ для React. Команди з кореня репозиторію; активація venv та зміна ExecutionPolicy не потрібні.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe scripts\run_demo.py
```

Відкрити **http://127.0.0.1:8000**. Demo: `admin` / `FacePass-Demo-2026!`. Після встановлення Python-залежностей demo запускається **однією останньою командою**, без інтернету, камер, моделей або ESP32. Зупинка: `Ctrl+C`.

## Реальні обличчя та USB-камера

```powershell
# Лише якщо моделей ще немає, потрібен доступ до GitHub:
.\.venv\Scripts\python.exe scripts\install_models.py --liveness
# Перевірка завантаження моделей без відкриття камери:
.\.venv\Scripts\python.exe scripts\run_camera.py --check
# Реальна USB-камера, окрема production-база, порт 8001:
.\.venv\Scripts\python.exe scripts\run_camera.py --camera 0
```

Команда `--check` перевіряє завантаження моделей розпізнавання й перевірки живості без відкриття камери. Код виходу 0 означає, що обидва компоненти готові. Якщо будь-який із них недоступний, код виходу 1. Камеру й сам допуск перевірте окремо.

Відкрийте http://127.0.0.1:8001/console/. Під час першого запуску задайте пароль адміністратора, створіть профіль у Users і пройдіть Enrollment на Local USB webcam. У Permissions надайте профілю доступ до Local webcam entrance. Якщо профіль і дозвіл уже є, перейдіть до Live Cameras → Start verification, виберіть профіль, камеру й метод Face. За стандартних налаштувань потрібні три послідовні збіги зі статусом LIVE та чинний дозвіл. Результат з’явиться в Events.

Для явної перевірки двох власних/дозволених зображень без дверей і збереження шаблонів:

```powershell
.\.venv\Scripts\python.exe scripts\check_face.py --reference reference.jpg --probe probe.jpg --consent
```

Деталі: [Real face verification](docs/real-face-verification.md).

У поточному робочому середовищі `.venv` уже має доступ до встановлених Python-пакетів; `wsproto` та `pyserial` встановлено з локального кешу. Повторне завантаження пакетів не потрібне для запуску на цьому комп'ютері.

## React frontend

```powershell
npm.cmd --prefix frontend install
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe scripts\run_demo.py
```

Готовий React build обслуговується за `/app/` (головна `/` також відкриває його). Recovery-консоль завжди доступна за `/console/`. Для розробки запустіть backend і в іншому терміналі `npm.cmd --prefix frontend run dev`; відкрити `http://127.0.0.1:5173/app/`. Vite проксіює API, WebSocket і recovery-assets на backend.

## Сценарій демонстрації

1. Live Cameras: переглянути чотири джерела; додати, зупинити або перепідключити камеру.
2. Users → Alex Morgan → Enroll: пройти згоду, вибір камери та три синтетичні семпли.
3. Start verification: вибрати `FP-1001`, Main entrance та simulated outcome. Дозвіл на `door-1` уже є.
4. Hardware: побачити розблокування й автоматичне замикання віртуальних дверей.
5. Перевірити mismatch/spoof/uncertain, Events, відкликання згоди та System Monitor.

Автоматизований сценарій при запущеному backend:

```powershell
.\.venv\Scripts\python.exe demo\scenario.py
```

Альтернативний demo PIN Alex: `123451`. Сценарій змінює тільки demo workspace. Усі біометричні результати demo симульовані; CPU/RAM/FPS вимірюються реально.

## Тести та бенчмарки

```powershell
.\.venv\Scripts\python.exe scripts\test.py
node --test frontend/tests/utilities.test.mjs
.\.venv\Scripts\python.exe -m ruff check backend scripts demo benchmarks
# Потрібні Playwright та локальний Chromium/Chrome/Edge:
.\.venv\Scripts\python.exe scripts\browser_test.py
.\.venv\Scripts\python.exe benchmarks\run.py --seconds 10 --cameras 1 2 4 8 16
```

Фактично пройдено 41 backend-тестів, 3 frontend utility/API-тести та 8 браузерних груп сценаріїв recovery-консолі. Після останніх змін дивіться актуальний звіт у [Testing](docs/testing.md). Результати коротких benchmark-прогонів: [таблиця](docs/benchmarks.md), [сирі JSON-вимірювання](benchmarks/results.json). Це **не** бенчмарк реальної біометрії.

## Production configuration

```powershell
Copy-Item .env.example .env
$env:FACEPASS_ADMIN_PASSWORD = Read-Host 'Initial production admin password (12+ characters)'
.\.venv\Scripts\python.exe scripts\run_demo.py --mode production
```

Для секретного вводу використовуйте захищений локальний менеджер середовища; `Read-Host` вище не додає пароль до історії команд. Demo й production використовують окремі `data/demo/` та `data/production/`. Production починається без demo-користувачів і камер. Початковий пароль потрібен тільки для створення адміністратора; надалі його можна прибрати із середовища. Не запускайте кілька Uvicorn workers: модель і камера належать одному процесу.

## Структура та документація

`backend/app/` — API, cameras, vision, inference, verification, access, database, hardware, monitoring, events, services. `frontend/src/` — React/TypeScript; `frontend/offline/` — незалежна браузерна консоль. `firmware/` — ESP32/PlatformIO. `benchmarks/`, `demo/`, `scripts/` — відтворювані інструменти.

- [Installation](docs/installation.md) · [Architecture + Mermaid diagrams](docs/architecture.md)
- [API](docs/api.md) · [Configuration](docs/configuration.md) · [Demo](docs/demo.md)
- [Hardware](docs/hardware.md) · [Testing](docs/testing.md) · [Benchmarks](docs/benchmarks.md)
- [Security & privacy](docs/security.md) · [Models & licenses](models/README.md) · [Known limitations](docs/limitations.md)

Автоматична специфікація: `/openapi.json`; інтерактивна документація: `/docs` (Swagger assets можуть потребувати інтернету).
