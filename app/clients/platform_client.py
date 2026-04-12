from __future__ import annotations

import abc
import uuid
from dataclasses import dataclass
from typing import Any

import aiohttp

from app.config import AuthSettings, EndpointPaths, GraphQLOperations, PersistedQuery
from app.models.account import AccountConfig
from app.models.stream import ChannelInfo, PlaybackAccessToken, StreamInfo


@dataclass(slots=True)
class WatchSession:
    user_id: str
    client_session_id: str


class PlatformClient(abc.ABC):
    @abc.abstractmethod
    async def open(self) -> None: ...

    @abc.abstractmethod
    async def close(self) -> None: ...

    @abc.abstractmethod
    async def bootstrap(self) -> bool: ...

    @abc.abstractmethod
    async def resolve_channel(self, channel_login: str) -> ChannelInfo: ...

    @abc.abstractmethod
    async def resolve_stream(self, channel: ChannelInfo) -> StreamInfo: ...

    @abc.abstractmethod
    async def ensure_watch_session(self) -> WatchSession: ...

    @abc.abstractmethod
    async def send_minute_watched(self, channel: ChannelInfo, stream: StreamInfo) -> dict[str, Any]: ...


class HttpPlatformClient(PlatformClient):
    def __init__(
        self,
        base_http_url: str,
        client_id: str,
        account: AccountConfig,
        auth: AuthSettings,
        endpoints: EndpointPaths,
        gql_operations: GraphQLOperations,
        timeout: float = 10,
    ) -> None:
        self.base_http_url = base_http_url.rstrip("/")
        self.client_id = client_id
        self.account = account
        self.auth = auth
        self.endpoints = endpoints
        self.gql_operations = gql_operations
        self.timeout = timeout
        self._session: aiohttp.ClientSession | None = None
        self._watch_session: WatchSession | None = None

    async def open(self) -> None:
        if self._session and not self._session.closed:
            return
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=self.timeout),
            cookie_jar=aiohttp.CookieJar(unsafe=True),
            headers=self._base_headers(),
        )
        if self.account.session_cookie:
            self._session.cookie_jar.update_cookies({self.auth.cookie_name: self.account.session_cookie})

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    def _require_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            raise RuntimeError("HTTP session is not open")
        return self._session

    def _auth_token(self) -> str:
        return self.account.access_token

    def _base_headers(self) -> dict[str, str]:
        headers = {
            "Client-Id": self.client_id,
            self.auth.username_header_name: self.account.username,
        }
        if self.account.device_id:
            headers[self.auth.device_id_header_name] = self.account.device_id
        if self._watch_session:
            headers[self.auth.client_session_header_name] = self._watch_session.client_session_id
        token = self._auth_token()
        if self.auth.mode == "cookie":
            if self.account.session_cookie:
                headers["Cookie"] = f"{self.auth.cookie_name}={self.account.session_cookie}"
        elif token:
            headers[self.auth.header_name] = f"{self.auth.token_prefix}{token}"
        return headers

    async def bootstrap(self) -> bool:
        self._watch_session = None
        if await self._validate_auth():
            return True
        if not self.account.refresh_token:
            return False
        if not await self._refresh_auth():
            return False
        return await self._validate_auth()

    async def ensure_watch_session(self) -> WatchSession:
        if self._watch_session is not None:
            return self._watch_session
        user = await self._run_gql(
            self.gql_operations.get_id_from_login,
            {"login": self.account.username},
        )
        user_id = user.get("id")
        if not user_id:
            raise RuntimeError("unable to resolve viewer id")
        self._watch_session = WatchSession(user_id=str(user_id), client_session_id=uuid.uuid4().hex)
        session = self._require_session()
        session.headers.clear()
        session.headers.update(self._base_headers())
        return self._watch_session

    async def _validate_auth(self) -> bool:
        session = self._require_session()
        async with session.get(f"{self.base_http_url}{self.endpoints.auth_validate}") as resp:
            return resp.status == 200

    async def _refresh_auth(self) -> bool:
        session = self._require_session()
        payload: dict[str, str] = {
            "grant_type": "refresh_token",
            "refresh_token": self.account.refresh_token or "",
            "client_id": self.client_id,
        }
        if self.account.device_id:
            payload["device_id"] = self.account.device_id
        async with session.post(f"{self.base_http_url}{self.endpoints.auth_refresh}", data=payload) as resp:
            if resp.status != 200:
                return False
            refreshed = await resp.json()

        access = refreshed.get("access_token")
        if access:
            self.account.access_token = str(access)

        cookie = refreshed.get("session_cookie")
        if cookie:
            self.account.session_cookie = str(cookie)
            session.cookie_jar.update_cookies({self.auth.cookie_name: self.account.session_cookie})

        session.headers.clear()
        session.headers.update(self._base_headers())
        return True

    async def _run_gql(self, operation: PersistedQuery, variables: dict[str, Any]) -> dict[str, Any]:
        session = self._require_session()
        payload = {
            "operationName": operation.operation_name,
            "variables": variables,
            "extensions": {
                "persistedQuery": {"version": 1, "sha256Hash": operation.sha256_hash},
            },
        }
        async with session.post(f"{self.base_http_url}{self.endpoints.gql}", json=payload) as resp:
            resp.raise_for_status()
            body = await resp.json()
        if body.get("errors"):
            raise RuntimeError(f"gql {operation.operation_name} errors: {body['errors']}")
        data = body.get("data")
        if not isinstance(data, dict):
            raise RuntimeError(f"gql response missing data for {operation.operation_name}")
        return data

    async def resolve_channel(self, channel_login: str) -> ChannelInfo:
        data = await self._run_gql(
            self.gql_operations.get_id_from_login,
            {"login": channel_login},
        )
        user = data.get("user")
        if not isinstance(user, dict) or not user.get("id"):
            raise RuntimeError(f"channel not found for login={channel_login}")
        return ChannelInfo(
            broadcaster_id=str(user["id"]),
            channel_login=str(user.get("login", channel_login)),
            display_name=str(user.get("displayName", channel_login)),
            chat_room_id=str(user["id"]),
        )

    async def resolve_stream(self, channel: ChannelInfo) -> StreamInfo:
        data = await self._run_gql(
            self.gql_operations.stream_info_overlay_channel,
            {"channel": channel.channel_login},
        )
        user = data.get("user") or {}
        stream = user.get("stream")
        if not stream:
            return StreamInfo(stream_id=None, broadcast_id=None, is_live=False)

        settings = user.get("broadcastSettings") or {}
        game = settings.get("game") or {}
        return StreamInfo(
            stream_id=str(stream.get("id")) if stream.get("id") else None,
            broadcast_id=str(stream.get("id")) if stream.get("id") else None,
            is_live=True,
            title=settings.get("title"),
            game_id=str(game.get("id")) if game.get("id") is not None else None,
            game_name=game.get("displayName") or game.get("name"),
            started_at=stream.get("createdAt") or stream.get("startedAt"),
        )

    async def resolve_playback_access_token(self, channel_login: str) -> PlaybackAccessToken:
        data = await self._run_gql(
            self.gql_operations.playback_access_token,
            {
                "isLive": True,
                "isVod": False,
                "login": channel_login,
                "playerType": "site",
                "vodID": "",
            },
        )
        token_data = data.get("streamPlaybackAccessToken") or {}
        signature = token_data.get("signature")
        value = token_data.get("value")
        if not signature or not value:
            raise RuntimeError("playback access token missing signature/value")
        return PlaybackAccessToken(signature=str(signature), value=str(value))

    async def send_minute_watched(self, channel: ChannelInfo, stream: StreamInfo) -> dict[str, Any]:
        if not stream.broadcast_id:
            raise RuntimeError("cannot send minute-watched without broadcast id")

        watch_session = await self.ensure_watch_session()
        await self.resolve_playback_access_token(channel.channel_login)
        payload = [
            {
                "event": "minute-watched",
                "properties": {
                    "broadcast_id": stream.broadcast_id,
                    "channel": channel.channel_login,
                    "channel_id": channel.broadcaster_id,
                    "live": True,
                    "player": "site",
                    "user_id": watch_session.user_id,
                },
            }
        ]
        if stream.game_id and stream.game_name:
            payload[0]["properties"]["game"] = stream.game_name
            payload[0]["properties"]["game_id"] = stream.game_id

        session = self._require_session()
        async with session.post(f"{self.base_http_url}{self.endpoints.spade}", json=payload) as resp:
            resp.raise_for_status()
            return await resp.json()


class MockPlatformClient(PlatformClient):
    def __init__(self, account: AccountConfig):
        self.account = account
        self.events: dict[str, int] = {}
        self._watch_session = WatchSession(user_id=f"uid-{account.username}", client_session_id="mock-session")

    async def open(self) -> None:
        return

    async def close(self) -> None:
        return

    async def bootstrap(self) -> bool:
        return bool(self.account.access_token)

    async def ensure_watch_session(self) -> WatchSession:
        return self._watch_session

    async def resolve_channel(self, channel_login: str) -> ChannelInfo:
        return ChannelInfo(
            broadcaster_id=f"uid-{channel_login}",
            channel_login=channel_login,
            display_name=channel_login,
            chat_room_id=f"uid-{channel_login}",
        )

    async def resolve_stream(self, channel: ChannelInfo) -> StreamInfo:
        return StreamInfo(stream_id=f"stream-{channel.broadcaster_id}", broadcast_id=f"stream-{channel.broadcaster_id}", is_live=True)

    async def send_minute_watched(self, channel: ChannelInfo, stream: StreamInfo) -> dict[str, Any]:
        self.events[self.account.username] = self.events.get(self.account.username, 0) + 1
        return {"ok": True, "count": self.events[self.account.username]}
