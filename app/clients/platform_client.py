from __future__ import annotations

import abc
import json
import uuid
from dataclasses import dataclass
from typing import Any

import aiohttp

from app.config import AuthSettings, EndpointPaths, GraphQLOperations, PersistedQuery
from app.models.account import AccountConfig
from app.models.stream import ChannelInfo, PlaybackAccessToken, StreamInfo, ViewerIdentity


@dataclass(slots=True)
class WatchSession:
    user_id: str
    client_session_id: str
    device_id: str
    client_version: str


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
        self._viewer_identity: ViewerIdentity | None = None
        self._playback_tokens: dict[str, PlaybackAccessToken] = {}
        self._client_session_id = uuid.uuid4().hex
        self._device_id = account.device_id or uuid.uuid4().hex
        self._auth_lock = None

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
        if self._auth_lock is None:
            import asyncio

            self._auth_lock = asyncio.Lock()

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    def _require_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            raise RuntimeError("HTTP session is not open")
        return self._session

    def _auth_token(self) -> str:
        return self.account.access_token or ""

    def _base_headers(self) -> dict[str, str]:
        headers = {
            "Client-Id": self.client_id,
            self.auth.username_header_name: self.account.username,
            self.auth.client_version_header_name: self.auth.client_version,
            self.auth.client_session_header_name: self._client_session_id,
            "User-Agent": self.auth.user_agent,
        }
        headers[self.auth.device_id_header_name] = self._device_id

        token = self._auth_token()
        if self.auth.mode == "cookie":
            if self.account.session_cookie:
                headers["Cookie"] = f"{self.auth.cookie_name}={self.account.session_cookie}"
        elif token:
            headers[self.auth.header_name] = f"{self.auth.token_prefix}{token}"
        return headers

    async def bootstrap(self) -> bool:
        self._playback_tokens.clear()
        self._watch_session = None
        self._viewer_identity = await self._validate_auth()
        if self._viewer_identity:
            return True
        if not self.account.refresh_token:
            return False
        if not await self._refresh_auth():
            return False
        self._viewer_identity = await self._validate_auth()
        return bool(self._viewer_identity)

    async def ensure_watch_session(self) -> WatchSession:
        if self._watch_session is not None:
            return self._watch_session

        viewer = self._viewer_identity
        if viewer is None:
            viewer = await self._validate_auth()
        if viewer is None:
            data = await self._run_gql(self.gql_operations.get_id_from_login, {"login": self.account.username})
            viewer = self._parse_viewer_identity(data.get("user"), expected_login=self.account.username)
        if viewer is None:
            raise RuntimeError("unable to resolve viewer id")

        self._watch_session = WatchSession(
            user_id=viewer.user_id,
            client_session_id=self._client_session_id,
            device_id=self._device_id,
            client_version=self.auth.client_version,
        )
        self.account.device_id = self._device_id
        self._viewer_identity = viewer

        session = self._require_session()
        session.headers.clear()
        session.headers.update(self._base_headers())
        return self._watch_session

    async def _validate_auth(self) -> ViewerIdentity | None:
        status, body = await self._request_json(
            "GET", self.endpoints.auth_validate, refresh_on_unauthorized=False
        )
        if status != 200 or not isinstance(body, dict):
            return None
        login = body.get("login")
        user_id = body.get("user_id")
        if login and user_id:
            return ViewerIdentity(login=str(login), user_id=str(user_id))
        return None

    async def _refresh_auth(self) -> bool:
        if self._auth_lock is None:
            raise RuntimeError("auth lock missing; open() was not called")
        async with self._auth_lock:
            return await self._refresh_auth_unlocked()

    async def _refresh_auth_unlocked(self) -> bool:
        payload: dict[str, str] = {
            "grant_type": "refresh_token",
            "refresh_token": self.account.refresh_token or "",
            "client_id": self.client_id,
        }
        status, refreshed = await self._request_json(
            "POST",
            self.endpoints.auth_refresh,
            data_payload=payload,
            refresh_on_unauthorized=False,
        )
        if status != 200 or not isinstance(refreshed, dict):
            return False

        access = refreshed.get("access_token")
        if not access:
            return False
        self.account.access_token = str(access)

        cookie = refreshed.get("session_cookie")
        if cookie:
            self.account.session_cookie = str(cookie)
            session = self._require_session()
            session.cookie_jar.update_cookies({self.auth.cookie_name: self.account.session_cookie})

        session = self._require_session()
        session.headers.clear()
        session.headers.update(self._base_headers())
        return True

    async def _read_response_body(self, resp: aiohttp.ClientResponse) -> Any:
        raw_text = await resp.text()
        if not raw_text:
            return None
        content_type = (resp.headers.get("Content-Type") or "").lower()
        if "json" in content_type:
            try:
                return json.loads(raw_text)
            except json.JSONDecodeError:
                return {"raw_text": raw_text}
        try:
            return json.loads(raw_text)
        except json.JSONDecodeError:
            return raw_text

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        json_payload: dict[str, Any] | list[dict[str, Any]] | None = None,
        data_payload: dict[str, str] | None = None,
        refresh_on_unauthorized: bool = True,
    ) -> tuple[int, Any]:
        session = self._require_session()
        kwargs: dict[str, Any] = {}
        if json_payload is not None:
            kwargs["json"] = json_payload
        if data_payload is not None:
            kwargs["data"] = data_payload

        async with session.request(method, f"{self.base_http_url}{path}", **kwargs) as resp:
            status = resp.status
            body = await self._read_response_body(resp)

        if status == 401 and refresh_on_unauthorized and self.account.refresh_token:
            refreshed = await self._refresh_auth()
            if refreshed:
                return await self._request_json(
                    method,
                    path,
                    json_payload=json_payload,
                    data_payload=data_payload,
                    refresh_on_unauthorized=False,
                )
        return status, body

    async def _run_gql(self, operation: PersistedQuery, variables: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "operationName": operation.operation_name,
            "variables": variables,
            "extensions": {
                "persistedQuery": {"version": 1, "sha256Hash": operation.sha256_hash},
            },
        }
        status, body = await self._request_json("POST", self.endpoints.gql, json_payload=payload)
        if status != 200:
            raise RuntimeError(
                f"gql {operation.operation_name} failed with status {status}: {body!r}"
            )
        if not isinstance(body, dict):
            raise RuntimeError(
                f"gql {operation.operation_name} expected JSON object response, got: {body!r}"
            )
        if body.get("errors"):
            raise RuntimeError(f"gql {operation.operation_name} errors: {body['errors']}")
        data = body.get("data")
        if not isinstance(data, dict):
            raise RuntimeError(f"gql response missing data for {operation.operation_name}")
        return data

    @staticmethod
    def _parse_viewer_identity(user: Any, expected_login: str) -> ViewerIdentity | None:
        if not isinstance(user, dict):
            return None
        user_id = user.get("id")
        login = user.get("login", expected_login)
        if not user_id:
            return None
        return ViewerIdentity(login=str(login), user_id=str(user_id))

    async def resolve_channel(self, channel_login: str) -> ChannelInfo:
        data = await self._run_gql(self.gql_operations.get_id_from_login, {"login": channel_login})
        user = data.get("user")
        if not isinstance(user, dict) or not user.get("id"):
            raise RuntimeError(f"channel not found for login={channel_login}")
        channel_id = str(user["id"])
        login = str(user.get("login", channel_login))
        return ChannelInfo(
            broadcaster_id=channel_id,
            channel_login=login,
            display_name=str(user.get("displayName", login)),
            chat_room_id=str(user.get("id", channel_id)),
        )

    async def resolve_stream(self, channel: ChannelInfo) -> StreamInfo:
        data = await self._run_gql(
            self.gql_operations.stream_info_overlay_channel,
            {"channel": channel.channel_login},
        )
        user = data.get("user")
        if not isinstance(user, dict):
            return StreamInfo(stream_id=None, broadcast_id=None, is_live=False)

        stream = user.get("stream")
        if stream is None:
            return StreamInfo(stream_id=None, broadcast_id=None, is_live=False)

        settings = user.get("broadcastSettings") or {}
        game = settings.get("game") or {}
        stream_id = str(stream.get("id")) if stream.get("id") is not None else None
        return StreamInfo(
            stream_id=stream_id,
            broadcast_id=stream_id,
            is_live=bool(stream_id),
            channel_id=str(user.get("id", channel.broadcaster_id)),
            title=settings.get("title"),
            game_id=str(game.get("id")) if game.get("id") is not None else None,
            game_name=game.get("displayName") or game.get("name"),
            started_at=stream.get("createdAt") or stream.get("startedAt"),
            viewers_count=int(stream.get("viewersCount")) if stream.get("viewersCount") is not None else None,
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
        token_data = data.get("streamPlaybackAccessToken")
        if not isinstance(token_data, dict):
            raise RuntimeError("playback access token missing")
        signature = token_data.get("signature")
        value = token_data.get("value")
        if not signature or not value:
            raise RuntimeError("playback access token missing signature/value")
        parsed = PlaybackAccessToken(signature=str(signature), value=str(value))
        self._playback_tokens[channel_login] = parsed
        return parsed

    async def send_minute_watched(self, channel: ChannelInfo, stream: StreamInfo) -> dict[str, Any]:
        if not stream.broadcast_id:
            raise RuntimeError("cannot send minute-watched without broadcast id")

        watch_session = await self.ensure_watch_session()
        if channel.channel_login not in self._playback_tokens:
            await self.resolve_playback_access_token(channel.channel_login)
        payload: list[dict[str, Any]] = [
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

        status, body = await self._request_json("POST", self.endpoints.spade, json_payload=payload)
        if status != 200:
            raise RuntimeError(f"spade failed with status {status}: {body!r}")
        return body


class MockPlatformClient(PlatformClient):
    def __init__(self, account: AccountConfig):
        self.account = account
        self.events: dict[str, int] = {}
        self._watch_session = WatchSession(
            user_id=f"uid-{account.username}",
            client_session_id="mock-session",
            device_id=account.device_id or "mock-device",
            client_version="stable",
        )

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
        return StreamInfo(
            stream_id=f"stream-{channel.broadcaster_id}",
            broadcast_id=f"stream-{channel.broadcaster_id}",
            is_live=True,
        )

    async def send_minute_watched(self, channel: ChannelInfo, stream: StreamInfo) -> dict[str, Any]:
        self.events[self.account.username] = self.events.get(self.account.username, 0) + 1
        return {"ok": True, "count": self.events[self.account.username]}
