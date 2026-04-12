from __future__ import annotations

import asyncio

from aiohttp import WSMsgType, web

from mock_server.state import MockState


async def ws_chat(request: web.Request) -> web.WebSocketResponse:
    state: MockState = request.app["state"]
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    state.ws_connections_opened += 1

    username = ""
    room = ""
    token = ""
    authenticated = False
    cap_requested = False

    async def ping_task() -> None:
        while not ws.closed:
            await asyncio.sleep(1)
            await ws.send_str("PING :tmi.twitch.tv\r\n")

    pinger = asyncio.create_task(ping_task())
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue

            for line in [part for part in msg.data.split("\r\n") if part.strip()]:
                text = line.strip()
                if text.startswith("PASS "):
                    token = text.removeprefix("PASS ").strip().removeprefix("oauth:")
                    continue
                if text.startswith("NICK "):
                    username = text.removeprefix("NICK ").strip()
                    valid = state.valid_tokens.get(username) == token or state.valid_cookies.get(username) == token
                    if not valid:
                        await ws.send_str(":tmi.twitch.tv NOTICE * :Login authentication failed\r\n")
                        await ws.close()
                        break
                    authenticated = True
                    await ws.send_str(f":tmi.twitch.tv 001 {username} :Welcome, GLHF!\r\n")
                    await ws.send_str(f"@badge-info=;badges= :tmi.twitch.tv GLOBALUSERSTATE\r\n")
                    continue
                if text.startswith("CAP REQ"):
                    cap_requested = True
                    await ws.send_str(":tmi.twitch.tv CAP * ACK :twitch.tv/tags twitch.tv/commands\r\n")
                    continue
                if text.startswith("JOIN #"):
                    if not authenticated:
                        await ws.send_str(":tmi.twitch.tv NOTICE * :Login authentication failed\r\n")
                        await ws.close()
                        break
                    if not cap_requested:
                        await ws.send_str(":tmi.twitch.tv NOTICE * :You must request capabilities first\r\n")
                        await ws.close()
                        break
                    if state.fail_join_attempts_by_user.get(username, 0) > 0:
                        state.fail_join_attempts_by_user[username] -= 1
                        await ws.send_str(":tmi.twitch.tv NOTICE * :Login authentication failed\r\n")
                        await ws.close()
                        break
                    room = text.removeprefix("JOIN #").strip().lower()
                    state.room_members[room].add(username)
                    await ws.send_str(f":{username}!{username}@localhost JOIN #{room}\r\n")
                    await ws.send_str(f"@emote-only=0 :tmi.twitch.tv ROOMSTATE #{room}\r\n")
                    await ws.send_str(f"@badge-info=;badges= :tmi.twitch.tv USERSTATE #{room}\r\n")
                    if state.force_reconnect_once_by_user.get(username, 0) > 0:
                        state.force_reconnect_once_by_user[username] -= 1
                        await ws.send_str(":tmi.twitch.tv RECONNECT\r\n")
                    continue
                if text.startswith("PRIVMSG #"):
                    if not authenticated:
                        await ws.close()
                        break
                    prefix, _, payload = text.partition(" :")
                    room_name = prefix.removeprefix("PRIVMSG #").strip().lower()
                    chat = payload.strip()
                    state.chat_messages.append({"username": username, "room": room_name, "text": chat})
                    await ws.send_str(
                        f"@badge-info=;badges= :{username}!{username}@localhost PRIVMSG #{room_name} :{chat}\r\n"
                    )
                    continue
                if text.startswith("PONG"):
                    continue
    finally:
        pinger.cancel()
        await asyncio.gather(pinger, return_exceptions=True)
        if room and username in state.room_members[room]:
            state.room_members[room].remove(username)
        state.ws_connections_closed += 1

    return ws
