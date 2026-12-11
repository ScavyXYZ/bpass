import asyncio


class EventBus:
    def __init__(self):
        self.subscribers: set[asyncio.Queue] = set()
        self.dropped = 0

    def subscribe(self) -> asyncio.Queue:
        if len(self.subscribers) >= 32:
            raise RuntimeError("WebSocket subscriber limit reached")
        queue: asyncio.Queue = asyncio.Queue(maxsize=64)
        self.subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self.subscribers.discard(queue)

    def publish(self, kind: str, data: dict) -> None:
        for queue in self.subscribers.copy():
            if queue.full():
                queue.get_nowait()
                self.dropped += 1
            queue.put_nowait(dict(type=kind, data=data))
