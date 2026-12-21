"""One-way display of virtual terminal states. LEDs never authorize access."""

import asyncio
import logging
import threading
import time

import serial
from serial.tools import list_ports

logger = logging.getLogger(__name__)
HELLO = b"BPASS-LED/1"
PAID_SECONDS = 3
FAILED_SECONDS = 2
BLINK_HALF_PERIOD = 0.25


def find_board_port():
    # The stand uses a CH340 with no unique serial number. Do not guess between adapters.
    ports = [p.device for p in list_ports.comports() if (p.vid, p.pid) == (0x1A86, 0x7523)]
    if len(ports) != 1:
        raise OSError("Expected one CH340 adapter for BPASS LED auto-detection")
    return ports[0]


def resolve_points(store, names, mode):
    if not names:
        names = [f"door-{i}" for i in range(1, 5)] if mode == "demo" else ["webcam-door"]
    if len(names) > 5:
        raise ValueError("LED display supports up to five terminals")
    points = []
    for name in names:
        rows = store.all(
            """SELECT a.id FROM access_points a JOIN hardware_devices h ON a.id=h.access_point_id
               WHERE a.deleted_at IS NULL AND a.enabled=1 AND h.kind='mock' AND (a.id=? OR a.name=?)""",
            (name, name),
        )
        if len(rows) != 1 or rows[0]["id"] in points:
            raise ValueError(f"LED channel needs a unique active virtual terminal: {name}")
        points.append(rows[0]["id"])
    return points


def failure_light(remaining):
    # Start dark so a failure is immediately visible against steady red.
    if remaining <= 0:
        return "R"
    elapsed = FAILED_SECONDS - remaining
    return "-" if int(elapsed / BLINK_HALF_PERIOD) % 2 == 0 else "R"


def encode_frame(points, hardware, workers, *, checkout_camera=None, checkout_state="R"):
    if len(points) > 5:
        raise ValueError("LED display supports up to five terminals")
    if checkout_camera and len(points) > 4:
        raise ValueError("Checkout indication needs channel 5")
    workers = list(workers)
    active = {}
    now = time.monotonic()
    for worker in workers:
        if worker.status == "ONLINE":
            point = worker.config["access_point_id"]
            denied = getattr(worker, "last_denial_at", None)
            remaining = 0 if denied is None else FAILED_SECONDS - (now - denied)
            active[point] = max(active.get(point, 0), remaining)
    channels = []
    for point in points:
        state = hardware.snapshot(point)
        if point not in active or state["kind"] != "mock":
            channels.append("-")
        else:
            channels.append("G" if state["state"] == "UNLOCKED" else failure_light(active[point]))
    if checkout_camera:
        available = any(
            w.config.get("id") == checkout_camera and w.config.get("checkout") and w.status == "ONLINE"
            for w in workers
        )
        channels.extend("-" * (4 - len(channels)))
        channels.append(checkout_state if available else "-")
    return ("BP1:" + "".join(channels).ljust(4, "-") + "\n").encode("ascii")


def skip_second_pair(frame):
    """Keep the checkout in position five while skipping the disabled GPIO pair."""
    if not frame.startswith(b"BP1:"):
        return frame
    return frame[:5] + b"-" + frame[5:7] + frame[8:]


class LedDisplay:
    def __init__(self, port, points, *, checkout_camera=None):
        if len(points) > 5:
            raise ValueError("LED display supports up to five terminals")
        if checkout_camera and len(points) > 4:
            raise ValueError("Checkout indication needs channel 5")
        self.port = port
        self.active_port = None
        self.skip_second = False
        self.points = points
        self.checkout_camera = checkout_camera
        self.payment_state = "-"
        self.payment_until = 0.0
        self.connected = False
        self.stop = threading.Event()
        self.latest = (0.0, b"")

    def sync_layout(self, store):
        points = store.all(
            """SELECT a.id FROM access_points a JOIN hardware_devices h ON h.access_point_id=a.id
               WHERE a.deleted_at IS NULL AND a.enabled=1 AND h.kind='mock' ORDER BY a.rowid LIMIT 4"""
        )
        self.points = [row["id"] for row in points]
        checkout = store.one("SELECT id FROM cameras WHERE checkout=1 AND enabled=1 ORDER BY rowid LIMIT 1")
        camera = checkout["id"] if checkout else None
        if camera != self.checkout_camera:
            self.checkout_camera = camera
            self.payment_state, self.payment_until = "-", 0.0

    def status(self):
        return {"connected": self.connected, "port": self.active_port, "terminals": self.points,
                "checkout_camera": self.checkout_camera, "checkout_state": self.checkout_state()}

    def checkout_state(self):
        if not self.checkout_camera:
            return "-"
        remaining = self.payment_until - time.monotonic()
        if remaining <= 0:
            return "R"
        if self.payment_state == "G":
            return "G"
        return failure_light(remaining)

    def payment_started(self, camera):
        if camera == self.checkout_camera:
            self.payment_state, self.payment_until = "-", 0.0

    def payment_result(self, camera, paid):
        if camera == self.checkout_camera:
            self.payment_state = "G" if paid else "R"
            self.payment_until = time.monotonic() + (PAID_SECONDS if paid else FAILED_SECONDS)

    async def run(self, hardware, cameras):
        # Only the serial thread owns the port. Never queue old grants for replay.
        thread = threading.Thread(target=self._worker, daemon=True, name="bpass-led")
        thread.start()
        try:
            while True:
                frame = encode_frame(
                    self.points, hardware, cameras.workers.values(),
                    checkout_camera=self.checkout_camera, checkout_state=self.checkout_state(),
                )
                self.latest = (time.monotonic(), frame)
                await asyncio.sleep(0.1)
        finally:
            self.stop.set()
            await asyncio.to_thread(thread.join, 1)

    def _worker(self):
        warned = False
        while not self.stop.is_set():
            try:
                port = find_board_port() if self.port == "auto" else self.port
                with serial.Serial(port, 115200, timeout=0.05, write_timeout=0.2) as link:
                    self.skip_second = False
                    opened = time.monotonic()
                    last_hello = None
                    while not self.stop.is_set():
                        line = link.read_until(b"\n", size=64)
                        now = time.monotonic()
                        if line.strip() == b"MASK:10111":
                            self.skip_second = True
                        if line.strip() == HELLO:
                            if not self.connected:
                                logger.info("BPASS LED connected on %s", port)
                            self.active_port = port
                            last_hello = now
                            warned = False
                        self.connected = last_hello is not None and now - last_hello < 1.5
                        if self.port == "auto" and now - (last_hello or opened) > 4:
                            raise OSError("BPASS LED heartbeat lost")
                        updated, frame = self.latest
                        if self.connected and frame and now - updated < 0.4:
                            link.write(skip_second_pair(frame) if self.skip_second else frame)
                        self.stop.wait(0.05)
                    if self.connected:
                        count = 5 if self.checkout_camera else max(4, len(self.points))
                        link.write(("BP1:" + "-" * count + "\n").encode("ascii"))
            except (OSError, ValueError) as exc:
                if not warned:
                    logger.warning("LED display %s unavailable: %s", self.port, exc)
                    warned = True
            finally:
                self.connected = False
                self.active_port = None
            self.stop.wait(2)
