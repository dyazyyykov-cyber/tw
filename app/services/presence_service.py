from __future__ import annotations

import asyncio
import logging

from app.clients.stream_client import StreamClient
from app.config import PlatformConfig
from app.models.runtime import AccountRuntimeState
from app.models.stream import ChannelInfo
from app.utils.asyncio_utils import wait_for_stop_or_timeout
from app.utils.backoff import ExponentialBackoff


class PresenceService:
    def __init__(self, stream_client: StreamClient, config: PlatformConfig, logger: logging.Logger):
        self.stream_client = stream_client
        self.config = config
        self.logger = logger

    async def prepare_channel(self) -> ChannelInfo:
        return await self.stream_client.resolve_channel(self.config.platform.channel_login)

    async def run(self, state: AccountRuntimeState, stop_event: asyncio.Event) -> None:
        backoff = ExponentialBackoff(
            base_seconds=self.config.runtime.retry_base_seconds,
            max_seconds=self.config.runtime.retry_max_seconds,
        )
        channel = await self.prepare_channel()
        await self.stream_client.platform_client.ensure_watch_session()

        while not stop_event.is_set():
            try:
                stream = await self.stream_client.resolve_stream(channel)
                state.live = stream.is_live
                if not stream.is_live:
                    if self.config.presence.stop_when_offline:
                        self.logger.info("stream offline; stopping presence loop")
                        return
                    should_stop = await wait_for_stop_or_timeout(
                        stop_event, self.config.presence.offline_poll_interval_seconds
                    )
                    if should_stop:
                        return
                    continue

                await self.stream_client.minute_watched(channel, stream)
                state.minute_watched_count += 1
                state.heartbeat_count = state.minute_watched_count
                backoff.reset()
                should_stop = await wait_for_stop_or_timeout(
                    stop_event, self.config.presence.watch_interval_seconds
                )
                if should_stop:
                    return
            except Exception as exc:  # noqa: BLE001
                state.last_error = str(exc)
                delay = backoff.next_delay()
                self.logger.warning("presence failure; reconnect in %.1fs: %s", delay, exc)
                should_stop = await wait_for_stop_or_timeout(stop_event, delay)
                if should_stop:
                    return
