# Repository Guidelines

## Project Structure & Module Organization

- `backend/app/`: FastAPI, SQLite migrations, cameras, vision, access control and hardware.
- `backend/tests/`: pytest suite with temporary databases and synthetic/fake devices.
- `frontend/offline/`: primary Ukrainian console at `/console/`, entry point `prototype.js`.
- `frontend/src/`: optional React application at `/app/` after a build.
- `scripts/`: launchers, pinned model installation and browser walkthroughs.
- `firmware/led/`: ESP32 indicators; `firmware/` is separate model-door firmware.
- `docs/`: operator and development guides; `docs/showcase.md` covers the real presentation.

## Build, Test, and Development Commands

Python 3.12+ is required. Use a virtual environment; Windows CI runs Python 3.14.
Commands below run from the repository root after installing `backend/requirements-dev.txt`.

```powershell
.\.venv\Scripts\python.exe scripts/test.py
.\.venv\Scripts\python.exe -m ruff check backend scripts demo benchmarks
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -X utf8 scripts/school_test.py
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run test:components
npm.cmd --prefix frontend run build
```

`python scripts/run_school_demo.py` starts an isolated fictional-data presentation.
`python scripts/run_showcase.py --usb 0 1 2` starts real models with separate showcase data;
choose actual USB indices first. The last camera is the checkout. See `docs/showcase.md`.
Models are installed explicitly with `python scripts/install_models.py --liveness`.

## Coding Style & Naming Conventions

Follow the conventions of the language and framework selected for the project. Configure a formatter and linter early, and commit their configuration so contributors use consistent rules. Use the formatter's indentation defaults rather than introducing competing styles.

Choose descriptive names, keep naming consistent within each module, and avoid unrelated formatting changes in functional patches.

## Testing Guidelines

Add tests for changed access, payment, privacy and recovery behavior. Cover expected results and
failure paths. Exercise visible console workflows through `/console/` in a browser. Some tests skip
without local models, CUDA or an explicitly consented photo; report skips separately from passes.
Simulation tests do not establish biometric accuracy. Use disposable data and fake serial devices;
do not change a person's records or flash a controller as part of automated validation.

## Commit & Pull Request Guidelines

Use concise, imperative commit subjects and keep each commit focused.

Pull requests should explain the purpose, summarize changes, describe validation performed, and link relevant issues. Include screenshots for visible interface changes. Explicitly state when tests could not be run and why.

## Security & Configuration

Never commit credentials or local secrets. Provide example configuration with placeholder values, and exclude local environment files and generated artifacts through `.gitignore` when introducing them.

Keep API, vision and hardware responsibilities separate. Preserve fail-closed biometric checks,
fresh permission checks, payment idempotency and demo/real data separation. Do not substitute
simulation for unavailable models or silently lower identity/liveness thresholds for a presentation.
Use one backend process per database/camera set. Keep the primary console usable without Node
or an internet connection after setup. Never commit databases, keys, biometric media or model binaries.
