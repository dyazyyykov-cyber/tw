from __future__ import annotations

import asyncio
import logging

from app.clients.stream_client import StreamClient
from app.config import PlatformConfig
from app.models.runtime import AccountRuntimeState
from app.models.stream import ChannelInfo, StreamInfo
from app.utils.backoff import ExponentialBackoff


class PresenceService:
    def __init__(self, stream_client: StreamClient, config: PlatformConfig, logger: logging.Logger):
        self.stream_client = stream_client
        self.config = config
        self.logger = logger

    async def prepare(self) -> tuple[ChannelInfo, StreamInfo]:
        channel = await self.stream_client.resolve_channel(
            self.config.platform.channel_name,
            self.config.platform.room_name,
        )
        stream = await self.stream_client.resolve_stream(channel.channel_id)
        return channel, stream

    async def run(self, state: AccountRuntimeState, stop_event: asyncio.Event) -> None:
        backoff = ExponentialBackoff(
            base_seconds=self.config.runtime.retry_base_seconds,
            max_seconds=self.config.runtime.retry_max_seconds,
        )

        channel, stream = await self.prepare()
        while not stop_event.is_set():
            try:
                stream = await self.stream_client.resolve_stream(channel.channel_id)
                state.live = stream.is_live
                if not stream.is_live and self.config.presence.stop_when_offline:
                    self.logger.info("Stream offline; stopping presence")
                    return
                if stream.is_live:
                    await self.stream_client.heartbeat(channel, stream)
                    state.heartbeat_count += 1
                    self.logger.info("Heartbeat sent")
                backoff.reset()
                await asyncio.sleep(self.config.presence.heartbeat_interval_seconds)
            except Exception as exc:  # noqa: BLE001
                state.last_error = str(exc)
                delay = backoff.next_delay()
                self.logger.warning("Presence loop error; retrying in %.1fs: %s", delay, exc)
                await asyncio.sleep(delay)
