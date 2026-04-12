import json

import pytest

from app.config import load_accounts, load_platform_config, validate_accounts


def test_load_config(tmp_path):
    accounts = tmp_path / "accounts.json"
    accounts.write_text(
        json.dumps(
            [
                {"username": "a", "access_token": "t", "enabled": True},
                {"username": "b", "access_token": "t2", "enabled": False},
            ]
        )
    )
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text(
        """
platform:
  base_http_url: "http://localhost:8080"
  base_ws_url: "ws://localhost:8080/ws/chat"
  channel_login: "demo_channel"
  room_name: "demo_channel"
"""
    )

    loaded = load_accounts(accounts)
    platform = load_platform_config(cfg)

    assert len(loaded) == 1
    assert loaded[0].username == "a"
    assert str(platform.platform.base_http_url) == "http://localhost:8080/"


def test_validate_accounts_for_bearer_mode_allows_refresh_only():
    cfg = load_platform_config("platform_config.yaml")
    accounts = [load_accounts("accounts.json")[0].model_copy(update={"access_token": None, "refresh_token": "r"})]
    validate_accounts(accounts, cfg)


def test_validate_accounts_for_cookie_mode_requires_session_cookie():
    cfg = load_platform_config("platform_config.yaml")
    cfg.auth.mode = "cookie"
    accounts = [load_accounts("accounts.json")[0].model_copy(update={"access_token": None, "session_cookie": None})]
    with pytest.raises(ValueError):
        validate_accounts(accounts, cfg)
