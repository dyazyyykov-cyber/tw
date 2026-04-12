from app.clients.platform_client import HttpPlatformClient
from app.config import PlatformConfig
from app.models.account import AccountConfig


def _cfg(mock):
    return PlatformConfig.model_validate(
        {
            "platform": {
                "base_http_url": mock["http"],
                "base_ws_url": mock["ws"],
                "channel_login": "demo_channel",
                "room_name": "demo_channel",
            }
        }
    )


def test_http_client_reuses_persistent_session(running_mock_server):
    async def scenario():
        cfg = _cfg(running_mock_server)
        account = AccountConfig(username="viewer01", access_token="token-1")
        client = HttpPlatformClient(
            running_mock_server["http"],
            cfg.platform.client_id,
            account,
            cfg.auth,
            cfg.platform.endpoints,
            cfg.platform.gql_operations,
        )
        await client.open()
        sid = id(client._session)

        assert await client.bootstrap()
        channel = await client.resolve_channel("demo_channel")
        stream = await client.resolve_stream(channel)
        assert stream.is_live is True
        assert stream.broadcast_id == stream.stream_id

        watch = await client.ensure_watch_session()
        assert watch.user_id == "u-01"
        assert watch.client_session_id

        assert id(client._session) == sid
        await client.close()

    import asyncio

    asyncio.run(scenario())


def test_http_client_refresh_path(running_mock_server):
    async def scenario():
        cfg = _cfg(running_mock_server)
        account = AccountConfig(username="viewer01", access_token="wrong", refresh_token="refresh-1")
        client = HttpPlatformClient(
            running_mock_server["http"],
            cfg.platform.client_id,
            account,
            cfg.auth,
            cfg.platform.endpoints,
            cfg.platform.gql_operations,
        )
        await client.open()

        assert await client.bootstrap()
        assert account.access_token == "token-1"
        await client.close()

    import asyncio

    asyncio.run(scenario())


def test_http_client_cookie_auth_mode(running_mock_server):
    async def scenario():
        cfg = PlatformConfig.model_validate(
            {
                "platform": {
                    "base_http_url": running_mock_server["http"],
                    "base_ws_url": running_mock_server["ws"],
                    "channel_login": "demo_channel",
                    "room_name": "demo_channel",
                },
                "auth": {"mode": "cookie"},
            }
        )
        account = AccountConfig(username="viewer01", access_token=None, session_cookie="cookie-1")
        client = HttpPlatformClient(
            running_mock_server["http"],
            cfg.platform.client_id,
            account,
            cfg.auth,
            cfg.platform.endpoints,
            cfg.platform.gql_operations,
        )
        await client.open()

        assert await client.bootstrap()
        await client.close()

    import asyncio

    asyncio.run(scenario())


def test_http_client_watch_event_uses_required_headers(running_mock_server):
    async def scenario():
        cfg = _cfg(running_mock_server)
        account = AccountConfig(username="viewer01", access_token="token-1")
        client = HttpPlatformClient(
            running_mock_server["http"],
            cfg.platform.client_id,
            account,
            cfg.auth,
            cfg.platform.endpoints,
            cfg.platform.gql_operations,
        )
        await client.open()
        assert await client.bootstrap()

        channel = await client.resolve_channel("demo_channel")
        stream = await client.resolve_stream(channel)
        await client.send_minute_watched(channel, stream)

        events = running_mock_server["app"]["state"].auth_validate_events
        with_client = [e for e in events if e["client_session"] and e["device_id"]]
        assert with_client
        await client.close()

    import asyncio

    asyncio.run(scenario())


def test_http_client_auto_refreshes_after_401_during_runtime(running_mock_server):
    async def scenario():
        cfg = _cfg(running_mock_server)
        account = AccountConfig(username="viewer01", access_token="token-1", refresh_token="refresh-1")
        client = HttpPlatformClient(
            running_mock_server["http"],
            cfg.platform.client_id,
            account,
            cfg.auth,
            cfg.platform.endpoints,
            cfg.platform.gql_operations,
        )
        await client.open()
        assert await client.bootstrap()
        account.access_token = "expired"
        client._session.headers.clear()
        client._session.headers.update(client._base_headers())

        channel = await client.resolve_channel("demo_channel")
        assert channel.broadcaster_id == "channel-demo-1"
        assert account.access_token == "token-1"
        await client.close()

    import asyncio

    asyncio.run(scenario())


def test_http_client_request_json_handles_non_json_error_body(running_mock_server):
    async def scenario():
        cfg = _cfg(running_mock_server)
        account = AccountConfig(username="viewer01", access_token="token-1", refresh_token="refresh-1")
        client = HttpPlatformClient(
            running_mock_server["http"],
            cfg.platform.client_id,
            account,
            cfg.auth,
            cfg.platform.endpoints,
            cfg.platform.gql_operations,
        )
        await client.open()
        status, body = await client._request_json("GET", "/debug/plain-error")
        assert status == 502
        assert body == "upstream failed"
        await client.close()

    import asyncio

    asyncio.run(scenario())


def test_http_client_request_json_handles_empty_error_body(running_mock_server):
    async def scenario():
        cfg = _cfg(running_mock_server)
        account = AccountConfig(username="viewer01", access_token="token-1", refresh_token="refresh-1")
        client = HttpPlatformClient(
            running_mock_server["http"],
            cfg.platform.client_id,
            account,
            cfg.auth,
            cfg.platform.endpoints,
            cfg.platform.gql_operations,
        )
        await client.open()
        status, body = await client._request_json("GET", "/debug/empty-error")
        assert status == 503
        assert body is None
        await client.close()

    import asyncio

    asyncio.run(scenario())
