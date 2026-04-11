from __future__ import annotations

import abc
from typing import Any

import aiohttp

from app.config import AuthSettings, EndpointPaths
from app.models.account import AccountConfig
from app.models.stream import ChannelInfo, StreamInfo


class PlatformClient(abc.ABC):
    @abc.abstractmethod
    async def open(self) -> None: ...

    @abc.abstractmethod
    async def close(self) -> None: ...

    @abc.abstractmethod
    async def bootstrap(self) -> bool: ...

    @abc.abstractmethod
    async def resolve_channel(self, channel_name: str, room_name: str) -> ChannelInfo: ...

    @abc.abstractmethod
    async def resolve_stream(self, channel_id: str) -> StreamInfo: ...

    @abc.abstractmethod
    async def send_heartbeat(self, channel: ChannelInfo, stream: StreamInfo) -> dict[str, Any]: ...


class HttpPlatformClient(PlatformClient):
    """Per-account HTTP client with persistent session and auth bootstrap."""

    def __init__(
        self,
        base_http_url: str,
        account: AccountConfig,
        auth: AuthSettings,
        endpoints: EndpointPaths,
        timeout: float = 10,
    ) -> None:
        self.base_http_url = base_http_url.rstrip("/")
        self.account = account
        self.auth = auth
        self.endpoints = endpoints
        self.timeout = timeout
        self._session: aiohttp.ClientSession | None = None

    async def open(self) -> None:
        if self._session and not self._session.closed:
            return
        jar = aiohttp.CookieJar(unsafe=True)
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=self.timeout),
            cookie_jar=jar,
            headers=self._base_headers(),
        )
        if self.account.session_cookie:
            self._session.cookie_jar.update_cookies(
                {self.auth.cookie_name: self.account.session_cookie}
            )

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    def _require_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            raise RuntimeError("HTTP session is not open")
        return self._session

    def _auth_token(self) -> str:
        if self.auth.mode == "cookie":
            return self.account.session_cookie or self.account.access_token
        return self.account.access_token

    def _base_headers(self) -> dict[str, str]:
        token = self._auth_token()
        headers = {self.auth.username_header_name: self.account.username}
        if self.auth.mode == "cookie":
            if self.account.session_cookie:
                headers["Cookie"] = f"{self.auth.cookie_name}={self.account.session_cookie}"
        elif token:
            headers[self.auth.header_name] = f"{self.auth.token_prefix}{token}"
        return headers

    async def _post_json(self, path: str, payload: dict[str, Any]) -> aiohttp.ClientResponse:
        session = self._require_session()
        return await session.post(f"{self.base_http_url}{path}", json=payload)

    async def bootstrap(self) -> bool:
        session = self._require_session()
        payload: dict[str, Any] = {"device_id": self.account.device_id}
        async with session.post(
            f"{self.base_http_url}{self.endpoints.auth_validate}", json=payload
        ) as resp:
            if resp.status == 200:
                return True

        if not self.account.refresh_token:
            return False

        refresh_payload = {
            "refresh_token": self.account.refresh_token,
            "device_id": self.account.device_id,
        }
        async with session.post(
            f"{self.base_http_url}{self.endpoints.auth_refresh}", json=refresh_payload
        ) as refresh_resp:
            if refresh_resp.status != 200:
                return False
            refreshed = await refresh_resp.json()

        new_token = refreshed.get("access_token")
        new_cookie = refreshed.get("session_cookie")
        if new_token:
            self.account.access_token = str(new_token)
        if new_cookie:
            self.account.session_cookie = str(new_cookie)
            session.cookie_jar.update_cookies({self.auth.cookie_name: self.account.session_cookie})

        session.headers.clear()
        session.headers.update(self._base_headers())

        async with session.post(
            f"{self.base_http_url}{self.endpoints.auth_validate}", json=payload
        ) as resp:
            return resp.status == 200

    async def resolve_channel(self, channel_name: str, room_name: str) -> ChannelInfo:
        session = self._require_session()
        path = self.endpoints.channel_lookup.format(channel_name=channel_name)
        async with session.get(f"{self.base_http_url}{path}", params={"room": room_name}) as resp:
            resp.raise_for_status()
            return ChannelInfo.model_validate(await resp.json())

    async def resolve_stream(self, channel_id: str) -> StreamInfo:
        session = self._require_session()
        path = self.endpoints.stream_lookup.format(channel_id=channel_id)
        async with session.get(f"{self.base_http_url}{path}") as resp:
            resp.raise_for_status()
            return StreamInfo.model_validate(await resp.json())

    async def send_heartbeat(self, channel: ChannelInfo, stream: StreamInfo) -> dict[str, Any]:
        session = self._require_session()
        payload = {
            "channel_id": channel.channel_id,
            "stream_id": stream.stream_id,
            "broadcast_id": stream.broadcast_id,
        }
        async with session.post(
            f"{self.base_http_url}{self.endpoints.heartbeat}", json=payload
        ) as resp:
            resp.raise_for_status()
            return await resp.json()


class MockPlatformClient(PlatformClient):
    """In-memory fallback adapter primarily for unit tests."""

    def __init__(self, account: AccountConfig):
        self.account = account
        self.heartbeats: dict[str, int] = {}

    async def open(self) -> None:
        return

    async def close(self) -> None:
        return

    async def bootstrap(self) -> bool:
        return bool(self.account.access_token)

    async def resolve_channel(self, channel_name: str, room_name: str) -> ChannelInfo:
        return ChannelInfo(
            channel_id=f"chan-{channel_name}", channel_name=channel_name, room_name=room_name
        )

    async def resolve_stream(self, channel_id: str) -> StreamInfo:
        return StreamInfo(
            stream_id=f"stream-{channel_id}", broadcast_id=f"broadcast-{channel_id}", is_live=True
        )

    async def send_heartbeat(self, channel: ChannelInfo, stream: StreamInfo) -> dict[str, Any]:
        self.heartbeats[self.account.username] = self.heartbeats.get(self.account.username, 0) + 1
        return {"ok": True, "count": self.heartbeats[self.account.username]}
