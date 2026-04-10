from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, HttpUrl

from app.models.account import AccountConfig


class PlatformSettings(BaseModel):
    base_http_url: HttpUrl
    base_ws_url: str
    channel_name: str
    room_name: str


class AuthSettings(BaseModel):
    mode: Literal["bearer_token", "cookie"] = "bearer_token"
    header_name: str = "Authorization"
    token_prefix: str = "Bearer "


class PresenceSettings(BaseModel):
    enabled: bool = True
    heartbeat_interval_seconds: int = Field(default=60, ge=5)
    resolve_stream_before_start: bool = True
    stop_when_offline: bool = False


class ChatSettings(BaseModel):
    enabled: bool = True
    canned_messages: list[str] = Field(default_factory=list)
    send_interval_seconds: int = Field(default=30, ge=1)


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
