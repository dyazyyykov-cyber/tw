import asyncio
from collections.abc import AsyncIterator


class MessageScheduler:
    def __init__(self, canned_messages: list[str], interval_seconds: int):
        self.canned_messages = canned_messages
        self.interval_seconds = interval_seconds

    async def run(self, stop_event: asyncio.Event) -> AsyncIterator[str]:
        if not self.canned_messages:
            return
        idx = 0
        while not stop_event.is_set():
            yield self.canned_messages[idx % len(self.canned_messages)]
            idx += 1
            await asyncio.sleep(self.interval_seconds)
