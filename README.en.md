# bpass

[Українська](README.md) · **English**

A local demonstration of face-based entry and checkout. Operators see live video, terminal decisions, indicator states and recent events in one web console. The host computer stores the data.

> **Scope.** Use under supervision with consenting participants and test balances. The ESP32 displays decisions through LEDs. Locks are simulated. No banking transactions occur. The simplified check can accept a printed photo.

## First run without cameras

Run in PowerShell from the repository root with Python 3.12 or later. The primary console requires only Python.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe scripts\run_demo.py
```

Open the [demo console](http://127.0.0.1:8000/console/). Use the demo credentials printed in the terminal. Decisions are simulated. Press Ctrl+C to stop.

## Using the stand

The current classic ESP32 layout supports **three entrances and a separate checkout**. GPIO23 and GPIO5 are disabled. If you already have a database, start with [the existing workspace instructions](docs/en/setup.md).

| Task | Guide |
|---|---|
| Install models, configure CUDA, select a database and mode | [Setup and configuration](docs/en/setup.md) |
| Check environment variables and defaults | [Configuration reference](docs/en/configuration.md) |
| Assign cameras, enroll a participant and run checkout | [Operator guide](docs/en/operator.md) |
| Wire the board, check pins and firmware | [ESP32 and LEDs](docs/en/esp32.md) |
| Interpret rejections, measurements and spoof risks | [Recognition](docs/en/recognition.md) |
| Manage access, backups and incidents | [Operations and data protection](docs/en/operations.md) |
| Integrate the API, change code and run tests | [Developer guide](docs/en/development.md) |

**Local links after starting the camera server**

[Console](http://127.0.0.1:8001/console/) · [Board](http://127.0.0.1:8001/console/?tab=board) · [Health](http://127.0.0.1:8001/health) · [API](http://127.0.0.1:8001/docs)

[Documentation index](docs/README.md) · [Models and terms](models/README.md) · [Measurement history](benchmarks/face_trials.results.json)
