import asyncio

import pytest

from app.clients.platform_client import HttpPlatformClient
from app.config import PlatformConfig
from app.models.account import AccountConfig
from app.services.account_runtime import AccountRuntime


@pytest.mark.asyncio
async def test_account_runtime_graceful_shutdown_closes_session(running_mock_server):
    cfg = PlatformConfig.model_validate(
        {
            "platform": {
                "base_http_url": running_mock_server["http"],
                "base_ws_url": running_mock_server["ws"],
                "channel_name": "demo_channel",
                "room_name": "demo_channel",
            },
            "presence": {"heartbeat_interval_seconds": 1},
            "chat": {"enabled": False},
            "runtime": {
                "retry_base_seconds": 0.1,
                "retry_max_seconds": 1,
                "concurrent_accounts_limit": 5,
            },
        }
    )
    account = AccountConfig(username="viewer01", access_token="token-1")
    client = HttpPlatformClient(
        running_mock_server["http"], account, cfg.auth, cfg.platform.endpoints
    )
    runtime = AccountRuntime(account, cfg, client)

    stop = asyncio.Event()
    task = asyncio.create_task(runtime.run(stop))
    await asyncio.sleep(1.2)
    stop.set()
    await asyncio.wait_for(task, timeout=2)

    assert client._session is not None
    assert client._session.closed is True


@pytest.mark.asyncio
async def test_account_runtime_shutdown_with_chat_enabled(running_mock_server):
    cfg = PlatformConfig.model_validate(
        {
            "platform": {
                "base_http_url": running_mock_server["http"],
                "base_ws_url": running_mock_server["ws"],
                "channel_name": "demo_channel",
                "room_name": "demo_channel",
            },
            "presence": {"enabled": False},
            "chat": {"enabled": True, "send_interval_seconds": 1, "canned_messages": ["hello"]},
            "runtime": {"retry_base_seconds": 0.1, "retry_max_seconds": 0.2},
        }
    )
    account = AccountConfig(username="viewer01", access_token="token-1")
    client = HttpPlatformClient(
        running_mock_server["http"], account, cfg.auth, cfg.platform.endpoints
    )
    runtime = AccountRuntime(account, cfg, client)

    stop = asyncio.Event()
    task = asyncio.create_task(runtime.run(stop))
    await asyncio.sleep(0.8)
    stop.set()
    await asyncio.wait_for(task, timeout=2)

    app_state = running_mock_server["app"]["state"]
    assert app_state.ws_connections_opened >= 1
    assert app_state.ws_connections_opened == app_state.ws_connections_closed
    assert client._session is not None
    assert client._session.closed is True
