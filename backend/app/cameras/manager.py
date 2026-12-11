import asyncio
from typing import Any

from app.cameras.worker import CameraWorker
from app.core.security import Vault
from app.database.store import Store


class CameraManager:
    def __init__(self, store: Store, vault: Vault):
        self.store = store
        self.vault = vault
        self.workers: dict[str, CameraWorker] = {}
        self.lock = asyncio.Lock()

    async def load(self) -> None:
        for config in self.store.all("SELECT * FROM cameras ORDER BY id"):
            await self.replace(config)

    async def replace(self, config: dict[str, Any]) -> None:
        async with self.lock:
            old = self.workers.pop(config["id"], None)
            if old:
                await asyncio.to_thread(old.stop)
            config = config.copy()
            if config["source"].startswith("enc:"):
                config["source"] = self.vault.decrypt(config["source"][4:].encode()).decode()
            worker = CameraWorker(config)
            self.workers[config["id"]] = worker
            worker.start()

    async def remove(self, camera_id: str) -> None:
        async with self.lock:
            worker = self.workers.pop(camera_id, None)
            if worker:
                await asyncio.to_thread(worker.stop)

    async def close(self) -> None:
        await asyncio.gather(*(self.remove(key) for key in list(self.workers)))

    def snapshots(self) -> list[dict[str, Any]]:
        return [{**w.config, **w.snapshot(), "source": "[configured]"} for w in self.workers.values()]
