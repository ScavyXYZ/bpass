[bpass](../../README.md) · [English](../en/setup.md)

# Запуск і конфігурація

Усі приклади розраховані на PowerShell у корені проєкту. Використовуйте окреме вікно для кожного режиму. Один процес має володіти базою, камерами й COM-портом. Якщо [сервер відповідає](http://127.0.0.1:8001/health), відкрийте консоль або спершу зупиніть попередній процес через Ctrl+C.

## Вибір режиму

| Запуск | Типова база | Результат |
|---|---|---|
| `run_demo.py` | `data/demo` | Синтетичні дані, порт 8000 |
| `run_camera.py` | `data/production` | Справжні моделі, суворий режим за замовчуванням, порт 8001 |
| `run_showcase.py` | `data/showcase/production` | Фіксований список USB, спрощена перевірка, порт 8001 |

`production` означає обробку реальних кадрів. Придатність до фізичного контролю доступу потребує окремої оцінки.

## Моделі та процесор

Після [створення середовища](../../README.md) зупиніть демо. Завантажувач перевіряє відбитки моделей за [маніфестом](../../backend/app/vision/assets.py). Для першого завантаження потрібне мережеве з’єднання.

```powershell
.\.venv\Scripts\python.exe scripts\install_models.py --liveness
.\.venv\Scripts\python.exe scripts\run_camera.py --device cpu --check
.\.venv\Scripts\python.exe scripts\run_showcase.py --list-devices
```

Перевірте успішне завантаження YuNet, SFace та двох MiniFASNet. `--check` не перевіряє зображення чи USB. Перелік пристроїв працює у Windows. Після заміни телефона звірте індекси ще раз.

## NVIDIA CUDA

Для GPU створіть інше середовище. У проєкті зафіксовано `onnxruntime-gpu==1.32.0`. Конфігурація стенда використовує CUDA 13 і cuDNN 9. Потрібні сумісні драйвер та бібліотеки. За потреби задайте `FACEPASS_CUDA_DLL_DIR` у поточному процесі, вказавши довірений каталог DLL.

```powershell
python -m venv .venv-cuda
.\.venv-cuda\Scripts\python.exe -m pip install -r backend\requirements-gpu.txt
.\.venv-cuda\Scripts\python.exe scripts\run_showcase.py --device cuda --check
```

Переконайтеся, що вивід містить `CUDAExecutionProvider`. YuNet працює на CPU. Для запуску на CPU замініть `.venv-cuda` на `.venv` і `cuda` на `cpu` у команді запуску.

## Наявний стенд із ручним призначенням камер

Цей варіант відтворює локальний запуск без створення USB-схеми. Використовуйте лише для наявної бази. Відкрийте чистий PowerShell без сторонніх змінних `FACEPASS_*`. Ключ має відповідати базі.

```powershell
$workspace = Join-Path $PWD 'data\showcase'
foreach ($file in 'facepass.sqlite3','template.key') {
    if (-not (Test-Path -LiteralPath "$workspace\production\$file" -PathType Leaf)) {
        throw "Missing $file. Check the workspace before starting."
    }
}
$env:FACEPASS_DATA_DIR = $workspace
$env:FACEPASS_DEVICE = 'cuda'
$env:FACEPASS_PROTOTYPE = 'true'
$env:FACEPASS_CLASSIC_CHECKS = 'true'
$env:FACEPASS_LED_PORT = 'auto'
$env:FACEPASS_LED_POINTS = '[]'
.\.venv-cuda\Scripts\python.exe scripts\run_demo.py --mode production --host 127.0.0.1 --port 8001
```

Тут `run_demo.py` запускає сервер з явно заданим `--mode production`. Залиште `FACEPASS_LED_CHECKOUT_CAMERA` незаданою. Перевірте локальний `.env` на конфлікти. Для суворої перевірки замініть значення `FACEPASS_CLASSIC_CHECKS` на `false` перед запуском. Для автоматичного пошуку потрібен один CH340.

## Новий стенд із трьома входами та касою

Замініть індекси прикладу фактичними. Останній індекс завжди відведений касі. Для нового стенда вибрано окремий каталог.

```powershell
.\.venv\Scripts\python.exe scripts\run_showcase.py --usb 0 1 2 3 --device cpu --led-port auto --data-dir data\rehearsal
```

- При першому запуску створіть пароль `admin` довжиною щонайменше 12 символів. Наступні запуски з тією самою базою зберігають пароль. Без плати пропустіть `--led-port auto`.
- `--configure-only` створює схему без запуску камер та облікового запису. Повторіть команду без цього параметра. Сценарій ігнорує файл `.env` і явно задає спрощений режим.
- Дозволено 3–5 різних індексів. На цій платі доступні три активні пари входів, тому оберіть чотири камери разом із касою. Інший порядок USB для існуючої бази може спричинити відмову запуску. Поверніть початковий список або виберіть новий каталог.

## Одна камера

```powershell
.\.venv\Scripts\python.exe scripts\run_camera.py --camera 0 --device cpu
```

`--camera` створює початковий термінал і камеру за їх відсутності. Далі використовуйте [інструкцію оператора](operator.md).

[Довідник конфігурації](configuration.md)
