"""Authenticated request/ACK serial protocol; hardware adapter intentionally opt-in."""

import asyncio
import hashlib
import hmac
import json
import secrets
import time


class SerialController:
    def __init__(self, port: str, key: bytes):
        if len(key) < 32:
            raise ValueError("Hardware key must be at least 32 bytes")
        import serial  # Optional dependency; absent ESP32 never prevents mock startup.

        self.serial = serial.Serial(port, 115200, timeout=1, write_timeout=1)
        self.key = key
        self.boot_id = ""
        self.sequence = 0
        self.last_seen = 0.0
        self.last_reply: dict = {}
        self.lock = asyncio.Lock()

    def _exchange(self, payload: str) -> dict:
        signature = hmac.new(self.key, payload.encode(), hashlib.sha256).hexdigest()
        self.serial.write(json.dumps(dict(payload=payload, mac=signature)).encode() + b"\n")
        raw = self.serial.read_until(b"\n", 1024)
        envelope = json.loads(raw)
        expected = hmac.new(self.key, envelope["payload"].encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, envelope["mac"]):
            raise RuntimeError("Invalid hardware response authentication")
        reply = json.loads(envelope["payload"])
        if not reply.get("ok"):
            raise RuntimeError("Hardware command rejected")
        self.last_seen = time.monotonic()
        self.last_reply = reply
        return reply

    async def heartbeat(self) -> dict:
        async with self.lock:
            challenge = secrets.token_hex(16)
            reply = await asyncio.to_thread(self._exchange, f"HELLO|{challenge}")
            if reply.get("id") != challenge:
                raise RuntimeError("Heartbeat challenge mismatch")
            self.boot_id = reply["boot"]
            self.sequence = int(reply["sequence"])
            return reply

    async def unlock(self, point_id: str, seconds: float, command_id: str) -> None:
        if not self.boot_id or time.monotonic() - self.last_seen > 5:
            await self.heartbeat()
        async with self.lock:
            self.sequence += 1
            payload = (
                f"OPEN|{self.boot_id}|{self.sequence}|{command_id}|{int(min(10, max(1, seconds)) * 1000)}"
            )
            reply = await asyncio.to_thread(self._exchange, payload)
            if (
                reply.get("id") != command_id
                or reply.get("sequence") != self.sequence
                or reply.get("boot") != self.boot_id
            ):
                raise RuntimeError("Unexpected command ACK")

    def snapshot(self, point_id: str) -> dict:
        connected = time.monotonic() - self.last_seen < 5
        return dict(
            kind="serial",
            connected=connected,
            simulated=False,
            state=self.last_reply.get("state", "UNKNOWN") if connected else "UNKNOWN",
            sensor=self.last_reply.get("sensor", "UNKNOWN") if connected else "UNKNOWN",
        )

    async def close(self) -> None:
        self.serial.close()
