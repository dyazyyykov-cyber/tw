from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, HttpUrl

from app.models.account import AccountConfig


class EndpointPaths(BaseModel):
    auth_validate: str = "/oauth2/validate"
    auth_refresh: str = "/oauth2/token"
    gql: str = "/gql"
    spade: str = "/spade"


class PersistedQuery(BaseModel):
    operation_name: str
    sha256_hash: str


class GraphQLOperations(BaseModel):
    get_id_from_login: PersistedQuery = Field(
        default_factory=lambda: PersistedQuery(
            operation_name="GetIDFromLogin",
            sha256_hash="94e82a7b1e3c21e186daa73ee2afc4b8f23bade1fbbff6fe8ac133f50a2f58ca",
        )
    )
    stream_info_overlay_channel: PersistedQuery = Field(
        default_factory=lambda: PersistedQuery(
            operation_name="VideoPlayerStreamInfoOverlayChannel",
            sha256_hash="198492e0857f6aedead9665c81c5a06d67b25b58034649687124083ff288597d",
        )
    )
    playback_access_token: PersistedQuery = Field(
        default_factory=lambda: PersistedQuery(
            operation_name="PlaybackAccessToken",
            sha256_hash="3093517e37e4f4cb48906155bcd894150aef92617939236d2508f3375ab732ce",
        )
    )


class PlatformSettings(BaseModel):
    base_http_url: HttpUrl
    base_ws_url: str
    channel_login: str
    room_name: str
    client_id: str = "kimne78kx3ncx6brgo4mv6wki5h1ko"
    endpoints: EndpointPaths = Field(default_factory=EndpointPaths)
    gql_operations: GraphQLOperations = Field(default_factory=GraphQLOperations)


class AuthSettings(BaseModel):
    mode: Literal["bearer_token", "cookie"] = "bearer_token"
    header_name: str = "Authorization"
    token_prefix: str = "OAuth "
    cookie_name: str = "auth-token"
    username_header_name: str = "X-Viewer-Login"
    device_id_header_name: str = "X-Device-Id"
    client_session_header_name: str = "Client-Session-Id"
    client_version_header_name: str = "Client-Version"
    client_version: str = "stable"
    user_agent: str = "Mozilla/5.0"


class PresenceSettings(BaseModel):
    enabled: bool = True
    watch_interval_seconds: int = Field(default=60, ge=1)
    offline_poll_interval_seconds: int = Field(default=30, ge=1)
    stop_when_offline: bool = False


class ChatSettings(BaseModel):
    enabled: bool = True
    transport_mode: Literal["irc_ws", "json_ws_mock"] = "irc_ws"
    canned_messages: list[str] = Field(default_factory=list)
    send_interval_seconds: int = Field(default=30, ge=1)
    join_timeout_seconds: int = Field(default=5, ge=1)


class RuntimeSettings(BaseModel):
    concurrent_accounts_limit: int = Field(default=20, ge=1)
    log_level: str = "INFO"
    retry_base_seconds: float = 2
    retry_max_seconds: float = 60


class PlatformConfig(BaseModel):
    platform: PlatformSettings
    auth: AuthSettings = Field(default_factory=AuthSettings)
    presence: PresenceSettings = Field(default_factory=PresenceSettings)
    chat: ChatSettings = Field(default_factory=ChatSettings)
    runtime: RuntimeSettings = Field(default_factory=RuntimeSettings)


def load_accounts(path: str | Path) -> list[AccountConfig]:
    with Path(path).open("r", encoding="utf-8") as f:
        data = json.load(f)
    return [AccountConfig.model_validate(item) for item in data if item.get("enabled", True)]


def load_platform_config(path: str | Path) -> PlatformConfig:
    with Path(path).open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return PlatformConfig.model_validate(data)


def validate_accounts(accounts: list[AccountConfig], config: PlatformConfig) -> None:
    for account in accounts:
        if config.auth.mode == "cookie":
            if not account.session_cookie:
                raise ValueError(
                    f"account '{account.username}' must include session_cookie in cookie mode"
                )
            continue

        if account.access_token:
            continue
        if account.refresh_token:
            continue
        raise ValueError(
            f"account '{account.username}' must include access_token or refresh_token in bearer_token mode"
        )
