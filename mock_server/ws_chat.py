from __future__ import annotations

import json

from aiohttp import WSMsgType, web

from mock_server.state import MockState


async def ws_chat(request: web.Request) -> web.WebSocketResponse:
    state: MockState = request.app["state"]
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    username = ""
    room = ""

    async for msg in ws:
        if msg.type != WSMsgType.TEXT:
            continue

        payload = json.loads(msg.data)
        ptype = payload.get("type")

        if ptype == "auth":
            candidate = payload.get("username", "")
            token = payload.get("token", "")
            valid = (
                state.valid_tokens.get(candidate) == token
                or state.valid_cookies.get(candidate) == token
            )
            if not valid:
                await ws.send_json({"type": "auth_error"})
                await ws.close()
                break
            username = candidate
            await ws.send_json({"type": "auth_ok"})

        elif ptype == "join":
            room = payload.get("room", "")
            state.room_members[room].add(username)
            await ws.send_json({"type": "join_ok", "room": room})

        elif ptype == "send":
            data = {
                "type": "message",
                "room": payload.get("room", room),
                "username": username,
                "text": payload.get("text", ""),
            }
            state.chat_messages.append(data)
            await ws.send_json(data)

    if room and username in state.room_members[room]:
        state.room_members[room].remove(username)
    return ws
