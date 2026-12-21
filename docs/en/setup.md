[bpass](../../README.en.md) · [Українська](../uk/setup.md)

# Setup and configuration

Run these PowerShell examples from the repository root. Use a fresh shell for each mode. One process should own the database, cameras and serial port. If the [server responds](http://127.0.0.1:8001/health), open the console or stop that process with Ctrl+C first.

## Choose a mode

| Launcher | Default database directory | Behavior |
|---|---|---|
| `run_demo.py` | `data/demo` | Synthetic data, port 8000 |
| `run_camera.py` | `data/production` | Real models, strict by default, port 8001 |
| `run_showcase.py` | `data/showcase/production` | Fixed USB list, simplified checks, port 8001 |

`production` selects real video processing. Suitability for physical access control requires a separate evaluation.

## Models and CPU

After [creating the environment](../../README.en.md), stop the demo. The installer checks model digests against the [manifest](../../backend/app/vision/assets.py). Initial downloads require connectivity.

```powershell
.\.venv\Scripts\python.exe scripts\install_models.py --liveness
.\.venv\Scripts\python.exe scripts\run_camera.py --device cpu --check
.\.venv\Scripts\python.exe scripts\run_showcase.py --list-devices
```

Verify YuNet, SFace and both MiniFASNet models load. `--check` does not test video or USB. Device enumeration is Windows-only. Recheck indices after replacing a phone.

## NVIDIA CUDA

Create a separate environment for the GPU. The project pins `onnxruntime-gpu==1.32.0`. The stand uses CUDA 13 and cuDNN 9. Install compatible drivers and libraries separately. If necessary, set `FACEPASS_CUDA_DLL_DIR` in the current shell to a trusted DLL directory.

```powershell
python -m venv .venv-cuda
.\.venv-cuda\Scripts\python.exe -m pip install -r backend\requirements-gpu.txt
.\.venv-cuda\Scripts\python.exe scripts\run_showcase.py --device cuda --check
```

Look for `CUDAExecutionProvider` in the output. YuNet runs on CPU. For a CPU launch, use `.venv` instead of `.venv-cuda` and replace the device value `cuda` with `cpu`.

## Existing stand with console-managed cameras

This reproduces the local launch without provisioning a USB layout. Use only with an existing database. Start in a clean PowerShell session without unrelated `FACEPASS_*` overrides. The key must belong to this database.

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

Here `run_demo.py` starts the server with an explicit `--mode production`. Leave `FACEPASS_LED_CHECKOUT_CAMERA` unset. Review the local `.env` for conflicts. For strict checks, set `FACEPASS_CLASSIC_CHECKS` to `false` before launch. Automatic discovery requires one CH340.

## New stand with three entrances and checkout

Replace the example indices with real ones. The last index always belongs to checkout. This example uses a separate directory for the new stand.

```powershell
.\.venv\Scripts\python.exe scripts\run_showcase.py --usb 0 1 2 3 --device cpu --led-port auto --data-dir data\rehearsal
```

- On first start, create an `admin` password of at least 12 characters. Subsequent starts with that database preserve it. Omit `--led-port auto` when no board is present.
- `--configure-only` prepares the layout without opening cameras or creating an account. Repeat without that option to start. The script ignores the `.env` file and explicitly selects simplified checks.
- The CLI accepts 3–5 distinct indices. This board has three active entrance pairs, so use four cameras including checkout. A changed USB order may prevent startup with an existing database. Restore the original list or choose a new directory.

## Single camera

```powershell
.\.venv\Scripts\python.exe scripts\run_camera.py --camera 0 --device cpu
```

`--camera` creates a starter terminal and camera if missing. Continue with the [operator guide](operator.md).

[Configuration reference](configuration.md)
