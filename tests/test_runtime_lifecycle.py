import asyncio

from app.clients.platform_client import HttpPlatformClient
from app.config import PlatformConfig
from app.models.account import AccountConfig
from app.services.account_runtime import AccountRuntime


def _cfg(mock, **overrides):
    base = {
        "platform": {
            "base_http_url": mock["http"],
            "base_ws_url": mock["ws"],
            "channel_login": "demo_channel",
            "room_name": "demo_channel",
        },
        "presence": {"watch_interval_seconds": 1},
        "chat": {"enabled": False},
        "runtime": {"retry_base_seconds": 0.1, "retry_max_seconds": 1},
    }
    for k, v in overrides.items():
        base[k] = v
    return PlatformConfig.model_validate(base)


def _client(mock, cfg, account):
    return HttpPlatformClient(
        mock["http"],
        cfg.platform.client_id,
        account,
        cfg.auth,
        cfg.platform.endpoints,
        cfg.platform.gql_operations,
    )


def test_account_runtime_graceful_shutdown_closes_session(running_mock_server):
    async def scenario():
        cfg = _cfg(running_mock_server)
        account = AccountConfig(username="viewer01", access_token="token-1")
        runtime = AccountRuntime(account, cfg, _client(running_mock_server, cfg, account))

        stop = asyncio.Event()
        task = asyncio.create_task(runtime.run(stop))
        await asyncio.sleep(1.2)
        stop.set()
        await asyncio.wait_for(task, timeout=2)

        assert runtime.platform_client._session is not None
        assert runtime.platform_client._session.closed is True

    asyncio.run(scenario())


def test_account_runtime_shutdown_with_chat_enabled(running_mock_server):
    async def scenario():
        cfg = _cfg(
            running_mock_server,
            presence={"enabled": False},
            chat={"enabled": True, "transport_mode": "irc_ws", "send_interval_seconds": 1, "canned_messages": ["hello"]},
            runtime={"retry_base_seconds": 0.1, "retry_max_seconds": 0.2},
        )
        account = AccountConfig(username="viewer01", access_token="token-1")
        runtime = AccountRuntime(account, cfg, _client(running_mock_server, cfg, account))

        stop = asyncio.Event()
        task = asyncio.create_task(runtime.run(stop))
        await asyncio.sleep(0.8)
        stop.set()
        await asyncio.wait_for(task, timeout=2)

        app_state = running_mock_server["app"]["state"]
        assert app_state.ws_connections_opened >= 1
        assert app_state.ws_connections_opened == app_state.ws_connections_closed

    asyncio.run(scenario())
