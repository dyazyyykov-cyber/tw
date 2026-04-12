import asyncio
from collections.abc import AsyncIterator

from app.utils.asyncio_utils import wait_for_stop_or_timeout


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
            should_stop = await wait_for_stop_or_timeout(stop_event, self.interval_seconds)
            if should_stop:
                return
