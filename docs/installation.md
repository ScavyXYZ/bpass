# Installation

> [Чинна інструкція](uk/setup.md) · [Current guide](en/setup.md) · [Index](README.md)

Use Python 3.12+ for the primary console. Node 22+ is needed for the optional React build and Node tests. Windows/Python 3.14 was exercised. Install Python dependencies in a project venv. Use `npm.cmd` in PowerShell when script execution policy blocks `npm.ps1`. No OS-wide changes or activation script is needed.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe scripts\run_demo.py
```

Open [the demo console](http://127.0.0.1:8000/console/). For USB/IP cameras, follow the [real camera setup](../README.md) and [operator guide](console.md). The primary console runs without npm.

Linux equivalent:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python scripts/run_demo.py
```

Linux has not been exercised here. OpenCV device indices depend on the OS. RTSP uses the OpenCV FFmpeg backend with bounded open/read timeouts; USB drivers may ignore timeout properties.

For React, run `npm.cmd --prefix frontend install` and `npm.cmd --prefix frontend run build`. Build assets are served by the same backend, avoiding CORS and cross-origin session cookies. The dependency-free console is available immediately at `/console/`. Stop/restart the backend after creating `frontend/dist/`, because static mounts are registered during application creation.

## NVIDIA CUDA

Створіть окреме середовище без глобальних пакетів Python. Пакети `onnxruntime` і `onnxruntime-gpu` надають той самий модуль. Встановлюйте лише один із них у кожному середовищі.

```powershell
python -m venv .venv-cuda
.\.venv-cuda\Scripts\python.exe -m pip install -r backend\requirements-gpu.txt
```

Перевірена конфігурація на Windows використовує Python 3.14, `onnxruntime-gpu==1.32.0` та бібліотеки CUDA 13 і cuDNN 9. Драйвер NVIDIA та сумісні бібліотеки потрібні окремо. Якщо сумісна збірка PyTorch вже містить ці DLL, задайте абсолютний шлях до її каталогу `torch/lib` у локальному `.env` як `FACEPASS_CUDA_DLL_DIR`. Завантажуються бібліотеки з указаного каталогу, імпорт PyTorch програмі не потрібен. Використовуйте лише довірений каталог. Якщо бібліотеки доступні через стандартний пошук ONNX Runtime, залиште змінну незаданою.

```powershell
.\.venv-cuda\Scripts\python.exe scripts\run_camera.py --device cuda --check
.\.venv-cuda\Scripts\python.exe scripts\run_camera.py --device cuda
```

Прапорець `--check` виконує пробні обчислення без відкриття камери. Перед запуском переконайтеся, що [моделі](../models/README.md) встановлено. Якщо перевірка не проходить, перевірте драйвер через `nvidia-smi`, сумісність DLL та шлях до інтерпретатора. Для запуску на процесорі використовуйте `.\.venv\Scripts\python.exe scripts\run_camera.py --device cpu`.

## Browser tests

For browser tests, install `backend/requirements-dev.txt` and a Playwright Chromium browser (`python -m playwright install chromium`), or set `PLAYWRIGHT_CHROMIUM` to an existing Chrome/Edge executable. Existing local Puppeteer Chrome installations are detected automatically.

## Restricted/offline environment

Install packages and provision [the models](real-face-verification.md) before moving to an offline host. The demo uses synthetic sources and requires no model files.

No runtime CDN, remote video, or cloud inference is used by the operational console. React dependencies must be installed before building. Do not expose the development server directly to an untrusted network.
