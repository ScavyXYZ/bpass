import asyncio
import subprocess
import time
from collections import deque

import psutil

from app.cameras.manager import CameraManager


class MonitoringService:
    def __init__(self, cameras: CameraManager):
        self.cameras = cameras
        self.started = time.monotonic()
        self.process = psutil.Process()
        self.history: deque[dict] = deque(maxlen=120)
        self.gpu: dict = dict(
            utilization=None, vram_used_mb=None, vram_total_mb=None, name=None, available=False
        )
        self.cpu = 0.0
        psutil.cpu_percent()

    @staticmethod
    def read_gpu() -> dict:
        try:
            result = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=2,
                check=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            name, utilization, used, total = result.stdout.splitlines()[0].split(",")
            return dict(
                name=name.strip(),
                utilization=float(utilization),
                vram_used_mb=float(used),
                vram_total_mb=float(total),
                available=True,
            )
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            return dict(utilization=None, vram_used_mb=None, vram_total_mb=None, name=None, available=False)

    async def sample(self) -> dict:
        self.cpu = psutil.cpu_percent()
        self.gpu = await asyncio.to_thread(self.read_gpu)
        value = self.snapshot()
        self.history.append(
            dict(
                time=time.time(),
                cpu=self.cpu,
                ram_mb=value["process_ram_mb"],
                gpu=self.gpu["utilization"],
                latency_ms=value["inference_latency_ms"],
            )
        )
        return value

    def snapshot(self) -> dict:
        cameras = self.cameras.snapshots()
        ram = psutil.virtual_memory()
        latencies = [c["inference_latency_ms"] for c in cameras if c["inference_latency_ms"]]
        return dict(
            cpu_percent=self.cpu,
            ram_percent=ram.percent,
            ram_used_mb=round(ram.used / 1024**2),
            ram_total_mb=round(ram.total / 1024**2),
            process_ram_mb=round(self.process.memory_info().rss / 1024**2, 1),
            gpu=self.gpu,
            uptime_seconds=round(time.monotonic() - self.started),
            cameras=cameras,
            inference_latency_ms=round(sum(latencies) / len(latencies), 2) if latencies else 0,
            queue_size=sum(c["queue_size"] for c in cameras),
            queue_capacity=len(cameras),
            dropped_frames=sum(c["dropped_frames"] for c in cameras),
            errors=sum(c["errors"] for c in cameras),
            history=list(self.history),
        )
