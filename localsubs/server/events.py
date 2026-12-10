"""Live events from background jobs to the interface (Server-Sent Events).

Jobs run in threads; the hub hands their events to the asyncio loop that
serves the browser. The last event of each kind is kept, so a page that
connects late (or reloads) gets the current state right away.
"""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict


class EventHub:
    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self.last: dict[str, dict[str, dict]] = defaultdict(dict)

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    def publish(self, project_id: str, event: dict) -> None:
        """Safe to call from any thread."""
        if self.loop is None:
            return
        self.loop.call_soon_threadsafe(self._publish, project_id, event)

    def _publish(self, project_id: str, event: dict) -> None:
        self.last[project_id][event["type"]] = event
        for queue in list(self.subscribers[project_id]):
            queue.put_nowait(event)

    def forget(self, project_id: str, kind: str) -> None:
        self.last[project_id].pop(kind, None)

    async def stream(self, project_id: str):
        queue: asyncio.Queue = asyncio.Queue()
        self.subscribers[project_id].add(queue)
        try:
            for event in list(self.last[project_id].values()):
                yield _sse(event)
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    yield _sse(event)
                except asyncio.TimeoutError:
                    yield ": sigo aqui\n\n"
        finally:
            self.subscribers[project_id].discard(queue)


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
