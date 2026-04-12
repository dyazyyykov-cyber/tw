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
        "runtime": {"retry_base_seconds": 0.1, "retry_max_seconds": 0.2},
    }
    for key, value in overrides.items():
        base[key] = value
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


def test_multi_account_startup(running_mock_server):
    async def scenario():
        cfg = _cfg(
            running_mock_server,
            chat={"enabled": True, "transport_mode": "irc_ws", "send_interval_seconds": 1, "canned_messages": ["hello"]},
        )

        account1 = AccountConfig(username="viewer01", access_token="token-1")
        account2 = AccountConfig(username="viewer02", access_token="token-2")
        a1 = AccountRuntime(account1, cfg, _client(running_mock_server, cfg, account1))
        a2 = AccountRuntime(account2, cfg, _client(running_mock_server, cfg, account2))

        stop = asyncio.Event()
        t1 = asyncio.create_task(a1.run(stop))
        t2 = asyncio.create_task(a2.run(stop))

        await asyncio.sleep(2.5)
        stop.set()
        await asyncio.wait_for(asyncio.gather(t1, t2), timeout=3)

        assert a1.state.minute_watched_count >= 2
        assert a2.state.minute_watched_count >= 2

    asyncio.run(scenario())


def test_multi_account_isolation_and_failure_containment(running_mock_server):
    async def scenario():
        cfg = _cfg(running_mock_server)

        ok_account = AccountConfig(username="viewer01", access_token="token-1")
        bad_account = AccountConfig(username="viewer02", access_token="wrong")

        ok_client = _client(running_mock_server, cfg, ok_account)
        bad_client = _client(running_mock_server, cfg, bad_account)
        ok_runtime = AccountRuntime(ok_account, cfg, ok_client)
        bad_runtime = AccountRuntime(bad_account, cfg, bad_client)

        stop = asyncio.Event()
        ok_task = asyncio.create_task(ok_runtime.run(stop))
        bad_task = asyncio.create_task(bad_runtime.run(stop))

        bad_result = await asyncio.gather(bad_task, return_exceptions=True)
        await asyncio.sleep(1.2)
        stop.set()
        await asyncio.wait_for(ok_task, timeout=2)

        assert isinstance(bad_result[0], RuntimeError)
        assert ok_runtime.state.minute_watched_count >= 1
        assert ok_client._session is not bad_client._session
        assert ok_client._session is not None and ok_client._session.closed is True
        assert bad_client._session is not None and bad_client._session.closed is True

    asyncio.run(scenario())


def test_multi_account_cookie_auth_keeps_per_account_state(running_mock_server):
    async def scenario():
        cfg = _cfg(running_mock_server, auth={"mode": "cookie"})
        account1 = AccountConfig(username="viewer01", access_token="ignored", session_cookie="cookie-1")
        account2 = AccountConfig(username="viewer02", access_token="ignored", session_cookie="cookie-2")

        runtime1 = AccountRuntime(account1, cfg, _client(running_mock_server, cfg, account1))
        runtime2 = AccountRuntime(account2, cfg, _client(running_mock_server, cfg, account2))

        stop = asyncio.Event()
        t1 = asyncio.create_task(runtime1.run(stop))
        t2 = asyncio.create_task(runtime2.run(stop))
        await asyncio.sleep(1.2)
        stop.set()
        await asyncio.wait_for(asyncio.gather(t1, t2), timeout=3)

        events = running_mock_server["app"]["state"].auth_validate_events
        by_user = {event["username"]: event["cookie_token"] for event in events if event["cookie_token"]}
        assert by_user["viewer01"] == "cookie-1"
        assert by_user["viewer02"] == "cookie-2"

    asyncio.run(scenario())
