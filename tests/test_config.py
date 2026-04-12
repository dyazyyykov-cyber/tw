import json

from app.config import load_accounts, load_platform_config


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
