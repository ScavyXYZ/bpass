import asyncio
import logging
from typing import Any

from app.cameras.worker import CameraWorker
from app.core.security import Vault
from app.database.store import Store

logger = logging.getLogger(__name__)


class CameraManager:
    def __init__(self, store: Store, vault: Vault):
        self.store = store
        self.vault = vault
        self.workers: dict[str, CameraWorker] = {}
        self.lock = asyncio.Lock()
        self.preview: CameraWorker | None = None

    async def stop_preview(self, worker=None):
        # Called under self.lock. A previous request must not stop a newer one.
        if self.preview and (worker is None or self.preview is worker):
            await asyncio.to_thread(self.preview.stop)
            self.preview = None

    async def load(self) -> None:
        # Older workspaces may assign the same USB device twice. Prefer the
        # terminal/checkout over an unassigned preview without deleting either.
        for config in self.store.all(
            "SELECT * FROM cameras ORDER BY (access_point_id IS NOT NULL OR checkout=1) DESC, rowid"
        ):
            await self.replace(config)

    def source(self, config):
        value = config["source"]
        return self.vault.decrypt(value[4:].encode()).decode() if value.startswith("enc:") else value

    def conflict(self, config):
        if not config["enabled"] or config["source_type"] not in ("usb", "virtual"):
            return None
        index = int(self.source(config))
        for key, worker in self.workers.items():
            other = worker.config
            if (
                key != config.get("id")
                and other["enabled"]
                and other["source_type"] in ("usb", "virtual")
                and int(other["source"]) == index
            ):
                return f"USB №{index} вже використовує камера «{other['name']}». Змініть її призначення в розділі «Камери» або виберіть інший номер."
        return None

    async def replace(self, config: dict[str, Any]) -> None:
        async with self.lock:
            if self.preview and config["source_type"] in ("usb", "virtual"):
                await self.stop_preview()
            old = self.workers.pop(config["id"], None)
            if old:
                await asyncio.to_thread(old.stop)
            config = config.copy()
            config["source"] = self.source(config)
            conflict = self.conflict(config)
            if conflict:
                config["enabled"] = False
            worker = CameraWorker(config)
            self.workers[config["id"]] = worker
            if conflict:
                worker.status = "CONFLICT"
                worker.error = conflict
                logger.warning("duplicate_usb_camera_skipped", extra={"camera_id": config["id"]})
                return
            worker.start()

    async def remove(self, camera_id: str) -> None:
        async with self.lock:
            worker = self.workers.pop(camera_id, None)
            if worker:
                await asyncio.to_thread(worker.stop)

    async def close(self) -> None:
        async with self.lock:
            await self.stop_preview()
        await asyncio.gather(*(self.remove(key) for key in list(self.workers)))

    def snapshots(self) -> list[dict[str, Any]]:
        return [
            {
                **w.config,
                **w.snapshot(),
                "source": "[configured]",
                "usb_index": int(w.config["source"])
                if w.config["source_type"] in ("usb", "virtual")
                else None,
            }
            for w in self.workers.values()
        ]
