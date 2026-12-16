from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from collections.abc import AsyncIterator


class Hub:
    def __init__(self) -> None:
        self._queues: dict[str, set[asyncio.Queue]] = defaultdict(set)

    def subscribe(self, role: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._queues[role].add(queue)
        return queue

    def unsubscribe(self, role: str, queue: asyncio.Queue) -> None:
        self._queues[role].discard(queue)
        if not self._queues[role]:
            self._queues.pop(role, None)

    def publish(self, role: str, payload: dict) -> None:
        for queue in list(self._queues.get(role, ())):
            queue.put_nowait(dict(payload))

    def publish_all(self, snapshots: dict[str, dict]) -> None:
        for role, payload in snapshots.items():
            self.publish(role, payload)

    async def stream(self, role: str, initial: dict | None = None) -> AsyncIterator[str]:
        queue = self.subscribe(role)
        try:
            if initial is not None:
                yield f"data: {json.dumps(initial, ensure_ascii=False)}\n\n"
            while True:
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        finally:
            self.unsubscribe(role, queue)
