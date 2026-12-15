"""One-way display of virtual terminal states. LEDs never authorize access."""

import asyncio
import logging
import threading
import time

import serial

logger = logging.getLogger(__name__)
HELLO = b"BPASS-LED/1"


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


def encode_frame(points, hardware, workers, *, checkout_camera=None, checkout_state="-"):
    if len(points) > 5:
        raise ValueError("LED display supports up to five terminals")
    if checkout_camera and len(points) > 4:
        raise ValueError("Checkout indication needs channel 5")
    workers = list(workers)
    active = {w.config["access_point_id"] for w in workers if w.status == "ONLINE"}
    channels = []
    for point in points:
        state = hardware.snapshot(point)
        if point not in active or state["kind"] != "mock":
            channels.append("-")
        else:
            channels.append("G" if state["state"] == "UNLOCKED" else "R")
    if checkout_camera:
        available = any(
            w.config.get("id") == checkout_camera and w.config.get("checkout") and w.status == "ONLINE"
            for w in workers
        )
        channels.extend("-" * (4 - len(channels)))
        channels.append(checkout_state if available else "-")
    return ("BP1:" + "".join(channels).ljust(4, "-") + "\n").encode("ascii")


class LedDisplay:
    def __init__(self, port, points, *, checkout_camera=None):
        if len(points) > 5:
            raise ValueError("LED display supports up to five terminals")
        if checkout_camera and len(points) > 4:
            raise ValueError("Checkout indication needs channel 5")
        self.port = port
        self.points = points
        self.checkout_camera = checkout_camera
        self.payment_state = "-"
        self.payment_until = 0.0
        self.connected = False
        self.stop = threading.Event()
        self.latest = (0.0, b"")

    def status(self):
        return {"connected": self.connected, "terminals": self.points,
                "checkout_camera": self.checkout_camera, "checkout_state": self.checkout_state()}

    def checkout_state(self):
        return self.payment_state if time.monotonic() < self.payment_until else "-"

    def payment_started(self, camera):
        if camera == self.checkout_camera:
            self.payment_state, self.payment_until = "-", 0.0

    def payment_result(self, camera, paid):
        if camera == self.checkout_camera:
            self.payment_state = "G" if paid else "R"
            self.payment_until = time.monotonic() + 3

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
                with serial.Serial(self.port, 115200, timeout=0.05, write_timeout=0.2) as link:
                    last_hello = None
                    while not self.stop.is_set():
                        line = link.read_until(b"\n", size=64)
                        now = time.monotonic()
                        if line.strip() == HELLO:
                            last_hello = now
                            warned = False
                        self.connected = last_hello is not None and now - last_hello < 1.5
                        updated, frame = self.latest
                        if self.connected and frame and now - updated < 0.4:
                            link.write(frame)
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
            self.stop.wait(2)
