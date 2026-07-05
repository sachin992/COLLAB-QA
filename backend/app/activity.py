import asyncio
from collections import defaultdict
from typing import Any


class ActivityHub:
    def __init__(self) -> None:
        self._channels: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, session_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._channels[session_id].add(queue)
        return queue

    def unsubscribe(self, session_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._channels[session_id].discard(queue)
        if not self._channels[session_id]:
            self._channels.pop(session_id, None)

    async def publish(self, session_id: str, event: dict[str, Any]) -> None:
        for queue in list(self._channels.get(session_id, set())):
            await queue.put(event)


activity_hub = ActivityHub()
