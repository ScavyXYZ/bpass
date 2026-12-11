import asyncio
import json
import logging

from app.core.security import Vault
from app.database.store import Store
from app.hardware.controller import MockController
from app.hardware.serial_controller import SerialController

logger = logging.getLogger(__name__)


class HardwareRouter:
    """Isolates hardware failures per door. Demo is permanently mock-only."""

    def __init__(self, store: Store, vault: Vault, demo: bool):
        self.store, self.vault, self.demo = store, vault, demo
        self.mock = MockController()
        self.serials: dict[str, SerialController] = {}
        self.failed: dict[str, str] = {}

    async def load(self) -> None:
        for row in self.store.all("SELECT * FROM hardware_devices WHERE kind='serial'"):
            await self.configure(row["access_point_id"])

    async def configure(self, point_id: str) -> None:
        old = self.serials.pop(point_id, None)
        if old:
            await old.close()
        self.failed.pop(point_id, None)
        row = self.store.one("SELECT * FROM hardware_devices WHERE access_point_id=?", (point_id,))
        if not row or row["kind"] == "mock":
            return
        if self.demo:
            self.failed[point_id] = "Physical hardware blocked in demo mode"
            return
        try:
            configuration = json.loads(self.vault.decrypt(row["configuration"].encode()))
            controller = await asyncio.to_thread(
                SerialController, configuration["port"], configuration["key"].encode()
            )
            self.serials[point_id] = controller
            await controller.heartbeat()
        except Exception:
            self.failed[point_id] = "Serial controller unavailable; check port, key and firmware"
            logger.warning("hardware_configuration_unavailable")

    async def heartbeat(self) -> None:
        for point_id in list(self.failed):
            if point_id not in self.serials and not self.demo:
                await self.configure(point_id)

        async def check(point_id: str, controller: SerialController) -> None:
            try:
                await controller.heartbeat()
                self.failed.pop(point_id, None)
            except Exception:
                self.failed[point_id] = "Heartbeat failed"

        await asyncio.gather(*(check(key, controller) for key, controller in self.serials.items()))

    async def unlock(self, point_id: str, seconds: float, command_id: str) -> None:
        if point_id in self.failed:
            raise RuntimeError(self.failed[point_id])
        controller = self.serials.get(point_id)
        if controller:
            await controller.unlock(point_id, seconds, command_id)
        else:
            row = self.store.one("SELECT kind FROM hardware_devices WHERE access_point_id=?", (point_id,))
            if row and row["kind"] != "mock":
                raise RuntimeError("Configured hardware is unavailable")
            await self.mock.unlock(point_id, seconds, command_id)

    def snapshot(self, point_id: str) -> dict:
        if point_id in self.failed:
            return dict(
                kind="serial",
                connected=False,
                simulated=False,
                state="UNKNOWN",
                sensor="UNKNOWN",
                error=self.failed[point_id],
            )
        controller = self.serials.get(point_id)
        return controller.snapshot(point_id) if controller else self.mock.snapshot(point_id)

    async def close(self) -> None:
        for controller in self.serials.values():
            await controller.close()
        await self.mock.close()
