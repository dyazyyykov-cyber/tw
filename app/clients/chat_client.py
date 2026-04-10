from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

import websockets
from websockets.asyncio.client import ClientConnection

from app.models.message import ChatMessage


class ChatClient:
    # TODO(reference-repo): align chat frame schema with your backend if it differs from mock protocol.
    def __init__(self, ws_url: str, username: str, token: str):
        self.ws_url = ws_url
        self.username = username
        self.token = token
        self._conn: ClientConnection | None = None

    async def connect(self) -> None:
        self._conn = await websockets.connect(self.ws_url)
        await self._conn.send(json.dumps({"type": "auth", "username": self.username, "token": self.token}))

    async def join(self, room: str) -> None:
        assert self._conn
        await self._conn.send(json.dumps({"type": "join", "room": room}))

    async def send_message(self, room: str, text: str) -> None:
        assert self._conn
        await self._conn.send(json.dumps({"type": "send", "room": room, "text": text}))

    async def receive(self) -> AsyncIterator[dict]:
        assert self._conn
        while True:
            try:
                raw = await self._conn.recv()
            except websockets.ConnectionClosed:
                break
            yield json.loads(raw)

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()

    @staticmethod
    def parse_incoming(payload: dict) -> ChatMessage | None:
        if payload.get("type") != "message":
            return None
        return ChatMessage(username=payload["username"], room=payload["room"], text=payload["text"])

    async def wait_for_ack(self, timeout: float = 5) -> dict:
        assert self._conn
        raw = await asyncio.wait_for(self._conn.recv(), timeout=timeout)
        return json.loads(raw)
