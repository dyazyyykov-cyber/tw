from __future__ import annotations

import asyncio


async def wait_for_stop_or_timeout(stop_event: asyncio.Event, timeout_seconds: float) -> bool:
    """
    Wait for either stop_event or timeout.

    Returns True when stop_event is set, False when timeout elapsed.
    """
    if stop_event.is_set():
        return True
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=timeout_seconds)
        return True
    except asyncio.TimeoutError:
        return stop_event.is_set()
