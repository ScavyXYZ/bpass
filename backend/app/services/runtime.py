import asyncio
from datetime import datetime, timedelta, timezone

from app.access.controller import AccessController
from app.cameras.manager import CameraManager
from app.core.config import Config
from app.core.security import Vault
from app.database.seed import seed
from app.database.store import Store, utcnow
from app.events.bus import EventBus
from app.hardware.led import LedDisplay, resolve_points
from app.hardware.router import HardwareRouter
from app.inference.scheduler import InferenceScheduler
from app.monitoring.service import MonitoringService
from app.verification.manager import VerificationManager
from app.verification.turnstile import Turnstile, resolve_lanes
from app.verification.gallery import Gallery
from app.vision.engine import VisionEngine


class Runtime:
    def __init__(self, config: Config):
        self.config = config
        self.store = Store(config.directory / "facepass.sqlite3")
        seed(self.store, config)
        # Interrupted sessions must never resume an unlock after a restart.
        self.store.execute(
            "UPDATE verification_sessions SET state='VERIFICATION_FAILED',reason='Backend restarted',finished_at=? WHERE finished_at IS NULL",
            (utcnow(),),
        )
        self.vault = Vault(config.directory)
        self.bus = EventBus()
        self.cameras = CameraManager(self.store, self.vault)
        self.vision = VisionEngine(config)
        self.hardware = HardwareRouter(self.store, self.vault, config.mode == "demo")
        self.access = AccessController(self.store)
        self.verification = VerificationManager(
            config, self.store, self.cameras, self.vision, self.vault, self.access, self.hardware, self.bus
        )
        self.scheduler = InferenceScheduler(self.verification)
        self.monitor = MonitoringService(self.cameras)
        self.tasks: list[asyncio.Task] = []
        self.gates = {}
        self.gallery = Gallery(self.verification)
        self.payment_gallery = Gallery(self.verification, payments=True)
        self.payment_cameras = set()
        self.lane_tasks = {}
        self.led = None
        self.auto_led_layout = config.led_port == "auto" and not config.led_points and not config.led_checkout_camera
        if self.auto_led_layout:
            self.led = LedDisplay("auto", [])
            self.led.sync_layout(self.store)
        elif config.led_port:
            points = resolve_points(self.store, config.led_points, config.mode)
            self.led = LedDisplay(config.led_port, points, checkout_camera=config.led_checkout_camera)

    async def start(self) -> None:
        lanes = []
        if self.config.mode == "production" and self.config.turnstile_users and not self.config.prototype:
            lanes = resolve_lanes(self.store, self.config.turnstile_cameras)
        await self.hardware.load()
        await self.cameras.load()
        self.tasks = [asyncio.create_task(self.scheduler.run()), asyncio.create_task(self._telemetry())]
        if self.led:
            self.tasks.append(asyncio.create_task(self.led.run(self.hardware, self.cameras)))
        for camera, point in lanes:
            self.add_lane(camera, point)
        self.sync_lanes()

    def add_lane(self, camera, point):
        gate = Turnstile(self.verification, camera, point, self.gallery)
        self.gates[camera] = gate
        self.lane_tasks[camera] = asyncio.create_task(gate.run())
        self.spread_lanes()

    def spread_lanes(self):
        for index, gate in enumerate(self.gates.values()):
            gate.phase = index / len(self.gates)

    def sync_lanes(self):
        if self.auto_led_layout:
            self.led.sync_layout(self.store)
        if not self.config.prototype or self.config.mode != "production":
            return
        desired = {
            row["id"]: row["access_point_id"]
            for row in self.store.all(
                """SELECT c.id,c.access_point_id FROM cameras c JOIN hardware_devices h
               ON h.access_point_id=c.access_point_id JOIN access_points a ON a.id=c.access_point_id
               WHERE c.enabled=1 AND h.kind='mock' AND a.enabled=1 AND a.deleted_at IS NULL
               AND c.source_type IN ('usb','rtsp','http')"""
            )
        }
        for camera, gate in list(self.gates.items()):
            if desired.get(camera) != gate.point:
                self.lane_tasks.pop(camera).cancel()
                del self.gates[camera]
                self.spread_lanes()
        for camera, point in desired.items():
            if camera not in self.gates:
                self.add_lane(camera, point)

    async def _telemetry(self) -> None:
        tick = 0
        while True:
            value = await self.monitor.sample()
            await self.hardware.heartbeat()
            value["active_sessions"] = len(self.verification.active)
            value["hardware"] = self.doors()
            self.bus.publish("telemetry", value)
            if tick % 30 == 0:
                setting = self.store.one("SELECT value FROM settings WHERE key='retention_days'")
                days = int(setting["value"]) if setting else self.config.retention_days
                cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
                with self.store.transaction() as db:
                    db.execute("DELETE FROM access_events WHERE created_at<?", (cutoff,))
                    db.execute(
                        "DELETE FROM verification_sessions WHERE created_at<? AND finished_at IS NOT NULL",
                        (cutoff,),
                    )
                    db.execute("DELETE FROM system_events WHERE created_at<?", (cutoff,))
                    db.execute("DELETE FROM auth_sessions WHERE expires_at<?", (utcnow(),))
            tick += 1
            await asyncio.sleep(2)

    def doors(self) -> list[dict]:
        return [
            {**point, **self.hardware.snapshot(point["id"])}
            for point in self.store.all(
                "SELECT id,name,zone_id,enabled,unlock_seconds FROM access_points "
                "WHERE deleted_at IS NULL ORDER BY name"
            )
        ]

    async def close(self) -> None:
        self.scheduler.running = False
        self.tasks.extend(self.lane_tasks.values())
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        for key in list(self.verification.active):
            await self.verification.cancel_camera(key, "Backend shutdown")
        await self.cameras.close()
        await self.hardware.close()
