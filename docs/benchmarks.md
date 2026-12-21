# Benchmark results

> [Чинна інструкція](uk/recognition.md) · [Current guide](en/recognition.md) · [Index](README.md)
>
> Стенд / Showcase · 3 входи / entrances + 1 каса / checkout · `classic_checks=True` · [режими / modes](en/recognition.md)

Див. також [виміри точності на ORL, перевірку друкованих фото та швидкість одного й чотирьох потоків](recognition-uk.md).

Raw measurements and environment metadata: [`benchmarks/results.json`](../benchmarks/results.json). Baseline before capture cadence adjustment: [`results.initial.json`](../benchmarks/results.initial.json).

Command: `python benchmarks/run.py --seconds 5 --cameras 1 2 4 8 16` on Windows, Python 3.14, RTX 4060 visible to system telemetry. Each scale uses a separate temporary database and camera set, 1280×720 synthetic frames at target 30 capture FPS, one shared scheduler, repeated deterministic 1:1 demo verifications, JPEG encoding for every camera and real SQLite/event writes. Enrollment warms the pipeline before timing.

| Cameras | Mean capture FPS / camera | Simulated verification p95, ms | Process peak RSS, MB | System CPU mean, % | Errors |
|---:|---:|---:|---:|---:|---:|
| 1 | 30.01 | 34.72 | 74.9 | 9.47 | 0 |
| 2 | 30.00 | 90.02 | 92.1 | 12.00 | 0 |
| 4 | 30.03 | 193.32 | 114.8 | 15.79 | 0 |
| 8 | 29.99 | 399.26 | 145.5 | 28.37 | 0 |
| 16 | 30.01 | 976.96 | 241.5 | 42.22 | 0 |

Every source buffer stayed within its capacity of one frame. Zero source/scheduler errors occurred during these short runs. Reported inference work is the deterministic simulator (p95 0.06–0.09 ms), **not** YuNet/SFace or liveness. End-to-end measurements include scheduling/database/actuation processing but exclude human interaction. No real model, HTTP/browser transport, USB/RTSP source, or GPU inference workload was benchmarked.

GPU utilization/VRAM are machine-wide `nvidia-smi` samples, not memory allocated by bpass. The final runs observed approximately 372 MB total system GPU memory in use; the simulation uses CPU. Other desktop activity and the running demo backend could influence system CPU/GPU readings.

The first run measured roughly 21.3 capture FPS because relative Event waits accumulated Windows timer rounding. Using an absolute frame deadline removed that drift. Capture rates near 30 FPS do not imply 30 FPS in the browser: preview polling is deliberately lower and JPEG/browser scheduling introduces additional delay.

The 4-camera synthetic target passed the 500 ms demo latency goal in this run. The 16-camera p95 exceeded it. This does not establish production face-verification performance. JPEG encoding plus synchronous SQLite writes are likely scaling contributors; profile them with `python -m cProfile -o artifacts/benchmark.prof benchmarks/run.py --seconds 10 --cameras 16` before further optimization. No long-duration stability guarantee or 1080p result is claimed.

## Пошук серед 5 000 шаблонів

```powershell
.\.venv\Scripts\python.exe benchmarks\gallery_5000.py
```

Тест працює з готовими синтетичними векторами та перевіркою версії галереї SQLite. Для оцінки реальної затримки окремо виміряйте час від появи людини в кадрі до рішення за одночасної роботи всіх потрібних камер.

13 грудня 2026 року за 500 пошуків медіана становила 1,95 мс, 95-й перцентиль — 2,81 мс. Побудова матриці тривала 116,1 мс. Це один локальний прогін паралельно з іншими тестами.
