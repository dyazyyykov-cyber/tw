import asyncio

import pytest

from app.clients.chat_client import ChatClient


@pytest.mark.asyncio
async def test_chat_connect_join_send(running_mock_server):
    client = ChatClient(running_mock_server["ws"], "viewer01", "token-1")
    await client.connect()
    auth_ack = await client.wait_for_ack()
    assert auth_ack["type"] == "auth_ok"

    await client.join("demo_channel")
    join_ack = await client.wait_for_ack()
    assert join_ack["type"] == "join_ok"

    await client.send_message("demo_channel", "hello")
    msg = await client.wait_for_ack()
    assert msg["type"] == "message"
    assert msg["text"] == "hello"

    await client.close()
    await asyncio.sleep(0)
