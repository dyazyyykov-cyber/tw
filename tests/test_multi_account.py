import asyncio

from app.clients.platform_client import HttpPlatformClient
from app.config import PlatformConfig
from app.models.account import AccountConfig
from app.services.account_runtime import AccountRuntime


async def test_multi_account_startup(running_mock_server):
    cfg = PlatformConfig.model_validate(
        {
            "platform": {
                "base_http_url": running_mock_server["http"],
                "base_ws_url": running_mock_server["ws"],
                "channel_name": "demo_channel",
                "room_name": "demo_channel",
            },
            "presence": {"heartbeat_interval_seconds": 1},
            "chat": {"enabled": True, "send_interval_seconds": 1, "canned_messages": ["hello"]},
            "runtime": {
                "retry_base_seconds": 0.1,
                "retry_max_seconds": 1,
                "concurrent_accounts_limit": 5,
            },
        }
    )

    account1 = AccountConfig(username="viewer01", access_token="token-1")
    account2 = AccountConfig(username="viewer02", access_token="token-2")
    a1 = AccountRuntime(
        account1,
        cfg,
        HttpPlatformClient(running_mock_server["http"], account1, cfg.auth, cfg.platform.endpoints),
    )
    a2 = AccountRuntime(
        account2,
        cfg,
        HttpPlatformClient(running_mock_server["http"], account2, cfg.auth, cfg.platform.endpoints),
    )

    stop = asyncio.Event()
    t1 = asyncio.create_task(a1.run(stop))
    t2 = asyncio.create_task(a2.run(stop))

    await asyncio.sleep(2.5)
    stop.set()
    await asyncio.wait_for(asyncio.gather(t1, t2), timeout=3)

    assert a1.state.heartbeat_count >= 2
    assert a2.state.heartbeat_count >= 2
