"""Reproducible synthetic capture + simulated verification load. Not a face-model benchmark."""

import argparse
import asyncio
import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import Config
from app.database.store import utcnow
from app.services.runtime import Runtime


async def measure(count: int, seconds: float, width: int, height: int) -> dict:
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix=f"benchmark-{count}-", dir=artifacts))
    rt = Runtime(Config(data_dir=directory, mode="demo", max_cameras=16))
    rt.store.execute("DELETE FROM cameras")
    for index in range(count):
        rt.store.insert(
            "cameras",
            dict(
                id=f"bench-{index:02}",
                name=f"Synthetic {index + 1}",
                source_type="synthetic",
                source=str(index + 1),
                width=width,
                height=height,
                capture_fps=30,
                inference_fps=8,
                access_point_id="door-1",
            ),
        )
    # Every camera claims the same fictional user, never a search over identities.
    user = rt.store.one("SELECT * FROM users WHERE id='demo-1'")
    rt.store.insert(
        "consent_records",
        dict(id="benchmark-consent", user_id=user["id"], granted_at=utcnow(), policy_version="1.0"),
    )
    await rt.start()
    samples: list[dict] = []
    e2e: list[float] = []
    jpeg_ms: list[float] = []
    seen: set[str] = set()
    try:
        await asyncio.sleep(1)
        for key in rt.cameras.workers:
            rt.verification.create(user, key, "enroll")
        await asyncio.sleep(1.5)
        start = time.monotonic()
        while time.monotonic() - start < seconds:
            for key, worker in rt.cameras.workers.items():
                if key not in rt.verification.active and worker.status == "ONLINE":
                    rt.verification.create(user, key)
            # Same JPEG encoding path as real viewers; no JSON/base64 image transport.
            tick = time.perf_counter()
            await asyncio.gather(*(asyncio.to_thread(worker.jpeg) for worker in rt.cameras.workers.values()))
            jpeg_ms.append((time.perf_counter() - tick) * 1000)
            for row in rt.store.all(
                "SELECT id,latency_ms FROM verification_sessions WHERE finished_at IS NOT NULL AND latency_ms IS NOT NULL"
            ):
                if row["id"] not in seen:
                    seen.add(row["id"])
                    e2e.append(row["latency_ms"])
            samples.append(rt.monitor.snapshot())
            await asyncio.sleep(0.12)

        def percentile(values: list[float], fraction: float) -> float:
            return (
                round(sorted(values)[min(len(values) - 1, int((len(values) - 1) * fraction))], 2)
                if values
                else 0
            )

        fps = [statistics.mean([c["capture_fps_actual"] for c in s["cameras"]]) for s in samples]
        inf = [c["inference_latency_ms"] for s in samples for c in s["cameras"] if c["inference_latency_ms"]]
        return dict(
            cameras=count,
            resolution=f"{width}x{height}",
            duration_seconds=seconds,
            target_capture_fps=30,
            average_capture_fps_per_camera=round(statistics.mean(fps), 2),
            min_capture_fps=round(min(c["capture_fps_actual"] for s in samples for c in s["cameras"]), 2),
            simulated_inference_latency_p95_ms=percentile(inf, 0.95),
            simulated_verification_e2e_p50_ms=percentile(e2e, 0.5),
            simulated_verification_e2e_p95_ms=percentile(e2e, 0.95),
            completed_verifications=len(e2e),
            encode_all_cameras_p95_ms=percentile(jpeg_ms, 0.95),
            process_rss_peak_mb=max(s["process_ram_mb"] for s in samples),
            system_cpu_mean_percent=round(statistics.mean(s["cpu_percent"] for s in samples), 2),
            gpu=rt.monitor.gpu,
            queue_capacity=count,
            max_queue_size=max(s["queue_size"] for s in samples),
            source_errors=sum(w.errors for w in rt.cameras.workers.values()),
            scheduler_errors=rt.scheduler.errors,
            disclaimer="Real synthetic capture/JPEG workload; deterministic simulated identity inference; no face models, HTTP/browser transport or physical cameras measured. GPU/VRAM metrics are system-wide.",
        )
    finally:
        await rt.close()


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cameras", nargs="+", type=int, default=[1, 2, 4, 8, 16])
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--output", type=Path, default=ROOT / "benchmarks" / "results.json")
    args = parser.parse_args()
    if any(n < 1 or n > 16 for n in args.cameras) or args.seconds < 1:
        parser.error("Use 1–16 cameras and at least one second")
    results = []
    for count in args.cameras:
        result = await measure(count, args.seconds, args.width, args.height)
        results.append(result)
        print(json.dumps(result), flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(
            dict(
                platform=platform.platform(),
                python=platform.python_version(),
                timestamp=utcnow(),
                results=results,
            ),
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    asyncio.run(main())
