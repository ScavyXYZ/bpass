import asyncio
import time
from collections import OrderedDict
from typing import Protocol


class HardwareController(Protocol):
    async def unlock(self, point_id: str, seconds: float, command_id: str) -> None: ...
    def snapshot(self, point_id: str) -> dict: ...


class MockController:
    def __init__(self):
        self.deadlines: dict[str, float] = {}
        self.commands: OrderedDict[str, None] = OrderedDict()
        self.lock = asyncio.Lock()

    async def unlock(self, point_id: str, seconds: float, command_id: str) -> None:
        async with self.lock:
            if command_id in self.commands:
                return
            self.commands[command_id] = None
            if len(self.commands) > 1024:
                self.commands.popitem(last=False)
            self.deadlines[point_id] = time.monotonic() + min(10, max(1, seconds))

    def snapshot(self, point_id: str) -> dict:
        remaining = max(0, self.deadlines.get(point_id, 0) - time.monotonic())
        return dict(
            kind="mock",
            connected=True,
            simulated=True,
            state="UNLOCKED" if remaining else "LOCKED",
            remaining_seconds=round(remaining, 1),
            sensor="VIRTUAL",
        )

    async def close(self) -> None:
        self.deadlines.clear()
