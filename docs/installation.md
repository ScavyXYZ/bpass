# Installation

Use Python 3.12+ and Node 22+; Windows/Python 3.14 was exercised. Install Python dependencies in a project venv. Use `npm.cmd` in PowerShell when script execution policy blocks `npm.ps1`. No OS-wide changes or activation script is needed.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe scripts\run_demo.py
```

Linux equivalent:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python scripts/run_demo.py
```

Linux has not been exercised here. OpenCV device indices depend on the OS. RTSP uses the OpenCV FFmpeg backend with bounded open/read timeouts; USB drivers may ignore timeout properties.

For React, run `npm.cmd --prefix frontend install` and `npm.cmd --prefix frontend run build`. Build assets are served by the same backend, avoiding CORS and cross-origin session cookies. The dependency-free console is available immediately at `/console/`. Stop/restart the backend after creating `frontend/dist/`, because static mounts are registered during application creation.

Optional GPU inference: install `backend/requirements-gpu.txt` into a compatible Python/CUDA environment. Do not install CPU and GPU ONNX Runtime distributions together. Models are manually provisioned; see `models/README.md`. PyTorch is not required for inference; this avoids a large mandatory runtime when no training is performed.

For browser tests, install `backend/requirements-dev.txt` and a Playwright Chromium browser (`python -m playwright install chromium`), or set `PLAYWRIGHT_CHROMIUM` to an existing Chrome/Edge executable. Existing local Puppeteer Chrome installations are detected automatically.

## Restricted/offline environment

Network calls to package registries failed with WinError 10013/EACCES in this session. Existing system Python packages plus venv-local `wsproto`/`pyserial` recovered from pip cache allowed the backend and browser console to run. `scripts/find_cached_wheels.py` is an optional local-cache inspection utility, not a replacement for a dependency lock or installer. On a connected machine, use a clean venv and normal requirements installation.

No runtime CDN, remote video, or cloud inference is used by the operational console. React dependencies must be installed before building. Do not expose the development server directly to an untrusted network.
