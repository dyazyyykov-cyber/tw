from __future__ import annotations

import abc
from typing import Any

import aiohttp

from app.models.account import AccountConfig
from app.models.message import ChatMessage
from app.models.stream import ChannelInfo, StreamInfo


class PlatformClient(abc.ABC):
    @abc.abstractmethod
    async def validate_session(self, account: AccountConfig) -> bool: ...

    @abc.abstractmethod
    async def resolve_channel(self, account: AccountConfig, channel_name: str, room_name: str) -> ChannelInfo: ...

    @abc.abstractmethod
    async def resolve_stream(self, account: AccountConfig, channel_id: str) -> StreamInfo: ...

    @abc.abstractmethod
    async def send_heartbeat(self, account: AccountConfig, channel: ChannelInfo, stream: StreamInfo) -> dict[str, Any]: ...


class HttpPlatformClient(PlatformClient):
    # TODO(reference-repo): verify exact Twitch-like endpoint names if direct reference inspection is required.
    def __init__(self, base_http_url: str, timeout: float = 10) -> None:
        self.base_http_url = base_http_url.rstrip("/")
        self.timeout = timeout

    def _headers(self, account: AccountConfig) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {account.access_token}",
            "X-Username": account.username,
        }

    async def validate_session(self, account: AccountConfig) -> bool:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.timeout)) as session:
            async with session.post(
                f"{self.base_http_url}/auth/validate", headers=self._headers(account), json={"device_id": account.device_id}
            ) as resp:
                return resp.status == 200

    async def resolve_channel(self, account: AccountConfig, channel_name: str, room_name: str) -> ChannelInfo:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.timeout)) as session:
            async with session.get(
                f"{self.base_http_url}/channels/{channel_name}",
                params={"room": room_name},
                headers=self._headers(account),
            ) as resp:
                resp.raise_for_status()
                return ChannelInfo.model_validate(await resp.json())

    async def resolve_stream(self, account: AccountConfig, channel_id: str) -> StreamInfo:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.timeout)) as session:
            async with session.get(
                f"{self.base_http_url}/streams/{channel_id}", headers=self._headers(account)
            ) as resp:
                resp.raise_for_status()
                return StreamInfo.model_validate(await resp.json())

    async def send_heartbeat(self, account: AccountConfig, channel: ChannelInfo, stream: StreamInfo) -> dict[str, Any]:
        payload = {
            "channel_id": channel.channel_id,
            "stream_id": stream.stream_id,
            "broadcast_id": stream.broadcast_id,
        }
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.timeout)) as session:
            async with session.post(
                f"{self.base_http_url}/presence/heartbeat", headers=self._headers(account), json=payload
            ) as resp:
                resp.raise_for_status()
                return await resp.json()


class MockPlatformClient(PlatformClient):
    """In-memory fallback adapter primarily for unit tests."""

    def __init__(self) -> None:
        self.heartbeats: dict[str, int] = {}

    async def validate_session(self, account: AccountConfig) -> bool:
        return bool(account.access_token)

    async def resolve_channel(self, account: AccountConfig, channel_name: str, room_name: str) -> ChannelInfo:
        return ChannelInfo(channel_id=f"chan-{channel_name}", channel_name=channel_name, room_name=room_name)

    async def resolve_stream(self, account: AccountConfig, channel_id: str) -> StreamInfo:
        return StreamInfo(stream_id=f"stream-{channel_id}", broadcast_id=f"broadcast-{channel_id}", is_live=True)

    async def send_heartbeat(self, account: AccountConfig, channel: ChannelInfo, stream: StreamInfo) -> dict[str, Any]:
        self.heartbeats[account.username] = self.heartbeats.get(account.username, 0) + 1
        return {"ok": True, "count": self.heartbeats[account.username]}
