import asyncio
import logging

from app.clients.platform_client import HttpPlatformClient
from app.clients.stream_client import StreamClient
from app.config import PlatformConfig
from app.models.account import AccountConfig
from app.models.runtime import AccountRuntimeState
from app.services.presence_service import PresenceService


def test_presence_minute_watched_loop(running_mock_server):
    async def scenario():
        cfg = PlatformConfig.model_validate(
            {
                "platform": {
                    "base_http_url": running_mock_server["http"],
                    "base_ws_url": running_mock_server["ws"],
                    "channel_login": "demo_channel",
                    "room_name": "demo_channel",
                },
                "presence": {"watch_interval_seconds": 1},
                "chat": {"enabled": False},
                "runtime": {"retry_base_seconds": 0.1, "retry_max_seconds": 1},
            }
        )
        account = AccountConfig(username="viewer01", access_token="token-1")
        platform_client = HttpPlatformClient(
            running_mock_server["http"],
            cfg.platform.client_id,
            account,
            cfg.auth,
            cfg.platform.endpoints,
            cfg.platform.gql_operations,
        )
        await platform_client.open()
        assert await platform_client.bootstrap()

        service = PresenceService(StreamClient(platform_client), cfg, logging.getLogger("presence-test"))
        stop = asyncio.Event()
        state = AccountRuntimeState(username=account.username)
        task = asyncio.create_task(service.run(state, stop))
        await asyncio.sleep(2.4)
        stop.set()
        await asyncio.wait_for(task, timeout=2)

        assert state.minute_watched_count >= 2
        payloads = running_mock_server["app"]["state"].spade_payloads_by_user[account.username]
        assert payloads
        props = payloads[-1]["properties"]
        assert props["player"] == "site"
        assert props["user_id"] == "u-01"
        await platform_client.close()

    asyncio.run(scenario())


def test_presence_shutdown_does_not_wait_full_watch_interval(running_mock_server):
    async def scenario():
        cfg = PlatformConfig.model_validate(
            {
                "platform": {
                    "base_http_url": running_mock_server["http"],
                    "base_ws_url": running_mock_server["ws"],
                    "channel_login": "demo_channel",
                    "room_name": "demo_channel",
                },
                "presence": {"watch_interval_seconds": 60},
                "chat": {"enabled": False},
                "runtime": {"retry_base_seconds": 0.1, "retry_max_seconds": 1},
            }
        )
        account = AccountConfig(username="viewer01", access_token="token-1")
        platform_client = HttpPlatformClient(
            running_mock_server["http"],
            cfg.platform.client_id,
            account,
            cfg.auth,
            cfg.platform.endpoints,
            cfg.platform.gql_operations,
        )
        await platform_client.open()
        assert await platform_client.bootstrap()
        service = PresenceService(StreamClient(platform_client), cfg, logging.getLogger("presence-test"))
        stop = asyncio.Event()
        state = AccountRuntimeState(username=account.username)
        task = asyncio.create_task(service.run(state, stop))
        await asyncio.sleep(0.3)
        stop.set()
        await asyncio.wait_for(task, timeout=1)
        await platform_client.close()

    asyncio.run(scenario())
