import asyncio
import logging

import pytest

from app.clients.chat_client import ChatClient
from app.config import PlatformConfig
from app.models.account import AccountConfig
from app.models.runtime import AccountRuntimeState
from app.services.chat_service import ChatService


@pytest.mark.asyncio
async def test_chat_irc_connect_join_send(running_mock_server):
    client = ChatClient(running_mock_server["ws"], "viewer01", "token-1", "irc_ws")
    await client.connect()
    await client.authenticate()
    await client.join("demo_channel")
    await client.send_message("demo_channel", "hello")
    msg = await client.recv_message(timeout=1)
    assert msg is not None
    assert msg.text == "hello"
    await client.close()


@pytest.mark.asyncio
async def test_chat_service_shutdown_closes_websocket_and_exits_promptly(running_mock_server):
    cfg = PlatformConfig.model_validate(
        {
            "platform": {
                "base_http_url": running_mock_server["http"],
                "base_ws_url": running_mock_server["ws"],
                "channel_login": "demo_channel",
                "room_name": "demo_channel",
            },
            "chat": {
                "enabled": True,
                "transport_mode": "irc_ws",
                "send_interval_seconds": 1,
                "canned_messages": ["hello"],
            },
            "presence": {"enabled": False},
            "runtime": {"retry_base_seconds": 0.1, "retry_max_seconds": 0.2},
        }
    )
    service = ChatService(cfg, logger=logging.getLogger("test.chat"))
    account = AccountConfig(username="viewer01", access_token="token-1")
    state = AccountRuntimeState(username=account.username)

    stop = asyncio.Event()
    task = asyncio.create_task(service.run(account, state, stop))
    await asyncio.sleep(0.6)
    stop.set()
    await asyncio.wait_for(task, timeout=2)

    app_state = running_mock_server["app"]["state"]
    assert app_state.ws_connections_opened >= 1
    assert app_state.ws_connections_opened == app_state.ws_connections_closed


@pytest.mark.asyncio
async def test_chat_service_reconnects_on_join_failure(running_mock_server):
    app_state = running_mock_server["app"]["state"]
    app_state.fail_join_attempts_by_user["viewer01"] = 1
    cfg = PlatformConfig.model_validate(
        {
            "platform": {
                "base_http_url": running_mock_server["http"],
                "base_ws_url": running_mock_server["ws"],
                "channel_login": "demo_channel",
                "room_name": "demo_channel",
            },
            "chat": {
                "enabled": True,
                "transport_mode": "irc_ws",
                "send_interval_seconds": 1,
                "canned_messages": ["hello"],
            },
            "presence": {"enabled": False},
            "runtime": {"retry_base_seconds": 0.1, "retry_max_seconds": 0.2},
        }
    )
    service = ChatService(cfg, logger=logging.getLogger("test.chat"))
    account = AccountConfig(username="viewer01", access_token="token-1")
    state = AccountRuntimeState(username=account.username)

    stop = asyncio.Event()
    task = asyncio.create_task(service.run(account, state, stop))
    await asyncio.sleep(0.9)
    stop.set()
    await asyncio.wait_for(task, timeout=2)

    assert app_state.ws_connections_opened >= 2


@pytest.mark.asyncio
async def test_chat_irc_auth_failure(running_mock_server):
    client = ChatClient(running_mock_server["ws"], "viewer01", "wrong", "irc_ws")
    await client.connect()
    with pytest.raises(RuntimeError):
        await client.authenticate()
    await client.close()


def test_chat_client_irc_parser_handles_tags_prefix_and_trailing():
    raw = "@badge-info=;badges= :nick!nick@localhost PRIVMSG #room :hello there\r\n"
    env = ChatClient._decode_irc(raw)
    assert env.command == "PRIVMSG"
    assert env.params == ["#room", "hello there"]
    assert env.tags["badges"] == ""
