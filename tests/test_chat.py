import asyncio

import pytest

from app.clients.chat_client import ChatClient, ChatProtocol
from app.config import ChatProtocolSettings


@pytest.mark.asyncio
async def test_chat_connect_join_send(running_mock_server):
    protocol = ChatProtocol(ChatProtocolSettings())
    client = ChatClient(running_mock_server["ws"], "viewer01", "token-1", protocol)
    await client.connect()
    auth_ack = await client.authenticate()
    assert auth_ack["type"] == "auth_ok"

    join_ack = await client.join("demo_channel")
    assert join_ack["type"] == "join_ok"

    await client.send_message("demo_channel", "hello")
    msg = await client.wait_for_ack()
    assert msg["type"] == "message"
    assert msg["text"] == "hello"

    await client.close()
    await asyncio.sleep(0)
