from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass

import websockets
from websockets.asyncio.client import ClientConnection

from app.config import ChatProtocolSettings
from app.models.message import ChatMessage


@dataclass(slots=True)
class ChatProtocol:
    settings: ChatProtocolSettings

    def encode_auth(self, username: str, token: str) -> str:
        return json.dumps(
            {
                self.settings.type_field: self.settings.auth_type,
                self.settings.username_field: username,
                self.settings.token_field: token,
            }
        )

    def encode_join(self, room: str) -> str:
        return json.dumps(
            {self.settings.type_field: self.settings.join_type, self.settings.room_field: room}
        )

    def encode_send(self, room: str, text: str) -> str:
        return json.dumps(
            {
                self.settings.type_field: self.settings.send_type,
                self.settings.room_field: room,
                self.settings.text_field: text,
            }
        )

    def decode(self, raw: str) -> dict:
        return json.loads(raw)

    def is_auth_ok(self, payload: dict) -> bool:
        return payload.get(self.settings.type_field) == self.settings.auth_ok_type

    def parse_chat_message(self, payload: dict) -> ChatMessage | None:
        if payload.get(self.settings.type_field) != self.settings.message_type:
            return None
        return ChatMessage(
            username=str(payload[self.settings.username_field]),
            room=str(payload[self.settings.room_field]),
            text=str(payload[self.settings.text_field]),
        )


class ChatClient:
    def __init__(self, ws_url: str, username: str, token: str, protocol: ChatProtocol):
        self.ws_url = ws_url
        self.username = username
        self.token = token
        self.protocol = protocol
        self._conn: ClientConnection | None = None

    async def connect(self) -> None:
        self._conn = await websockets.connect(self.ws_url)

    async def authenticate(self) -> dict:
        conn = self._require_conn()
        await conn.send(self.protocol.encode_auth(self.username, self.token))
        return await self.wait_for_ack()

    async def join(self, room: str) -> dict:
        conn = self._require_conn()
        await conn.send(self.protocol.encode_join(room))
        return await self.wait_for_ack()

    async def send_message(self, room: str, text: str) -> None:
        conn = self._require_conn()
        await conn.send(self.protocol.encode_send(room, text))

    async def receive(self) -> AsyncIterator[dict]:
        conn = self._require_conn()
        while True:
            try:
                raw = await conn.recv()
            except websockets.ConnectionClosed:
                break
            yield self.protocol.decode(raw)

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()

    async def wait_for_ack(self, timeout: float = 5) -> dict:
        conn = self._require_conn()
        raw = await asyncio.wait_for(conn.recv(), timeout=timeout)
        return self.protocol.decode(raw)

    def parse_incoming(self, payload: dict) -> ChatMessage | None:
        return self.protocol.parse_chat_message(payload)

    def _require_conn(self) -> ClientConnection:
        if self._conn is None:
            raise RuntimeError("websocket is not connected")
        return self._conn
