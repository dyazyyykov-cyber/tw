import asyncio

from app.clients.platform_client import HttpPlatformClient
from app.clients.stream_client import StreamClient
from app.config import PlatformConfig
from app.models.account import AccountConfig
from app.models.runtime import AccountRuntimeState
from app.services.presence_service import PresenceService


async def test_presence_heartbeat_loop(running_mock_server):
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
            "runtime": {"retry_base_seconds": 0.1, "retry_max_seconds": 1, "concurrent_accounts_limit": 5},
        }
    )
    account = AccountConfig(username="viewer01", access_token="token-1")
    service = PresenceService(StreamClient(HttpPlatformClient(running_mock_server["http"])), cfg, __import__("logging").getLogger("t"))

    stop = asyncio.Event()
    state = AccountRuntimeState(username=account.username)
    task = asyncio.create_task(service.run(account, state, stop))
    await asyncio.sleep(2.4)
    stop.set()
    await asyncio.wait_for(task, timeout=2)

    assert state.heartbeat_count >= 2
