from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from json import JSONDecodeError

import websockets
from websockets.asyncio.client import ClientConnection

from app.models.message import ChatMessage


@dataclass(slots=True)
class ChatEnvelope:
    command: str
    params: list[str]
    raw: str


class ChatClient:
    def __init__(self, ws_url: str, username: str, token: str, transport_mode: str):
        self.ws_url = ws_url
        self.username = username
        self.token = token
        self.transport_mode = transport_mode
        self._conn: ClientConnection | None = None

    async def connect(self) -> None:
        self._conn = await websockets.connect(self.ws_url)

    async def authenticate(self) -> None:
        conn = self._require_conn()
        if self.transport_mode == "irc_ws":
            await conn.send(f"PASS oauth:{self.token}\r\n")
            await conn.send(f"NICK {self.username}\r\n")
            await conn.send("CAP REQ :twitch.tv/tags twitch.tv/commands\r\n")
            await self._wait_irc_welcome()
            return
        await conn.send(json.dumps({"type": "auth", "username": self.username, "token": self.token}))
        ack = await self.wait_for_raw()
        payload = self._decode_json(ack)
        if payload.get("type") != "auth_ok":
            raise RuntimeError(f"chat auth failed: {payload}")

    async def join(self, room: str, timeout: float = 5) -> None:
        conn = self._require_conn()
        if self.transport_mode == "irc_ws":
            await conn.send(f"JOIN #{room}\r\n")
            await self._wait_for_irc_command("JOIN", timeout=timeout)
            return
        await conn.send(json.dumps({"type": "join", "room": room}))
        ack = self._decode_json(await self.wait_for_raw(timeout=timeout))
        if ack.get("type") != "join_ok":
            raise RuntimeError(f"chat join failed: {ack}")

    async def send_message(self, room: str, text: str) -> None:
        conn = self._require_conn()
        if self.transport_mode == "irc_ws":
            await conn.send(f"PRIVMSG #{room} :{text}\r\n")
            return
        await conn.send(json.dumps({"type": "send", "room": room, "text": text}))

    async def recv_message(self, timeout: float = 0.5) -> ChatMessage | None:
        raw = await self.wait_for_raw(timeout=timeout)
        if raw is None:
            return None
        if self.transport_mode == "irc_ws":
            env = self._decode_irc(raw)
            if env.command == "PING":
                conn = self._require_conn()
                await conn.send("PONG :tmi.twitch.tv\r\n")
                return None
            if env.command != "PRIVMSG" or len(env.params) < 2:
                return None
            room = env.params[0].lstrip("#")
            return ChatMessage(username=self._nick_from_prefix(raw), room=room, text=env.params[1])

        payload = self._decode_json(raw)
        if payload.get("type") != "message":
            return None
        return ChatMessage(
            username=str(payload.get("username", "")),
            room=str(payload.get("room", "")),
            text=str(payload.get("text", "")),
        )

    async def wait_for_raw(self, timeout: float = 5) -> str | None:
        conn = self._require_conn()
        try:
            return await asyncio.wait_for(conn.recv(), timeout=timeout)
        except TimeoutError:
            return None

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            await self._conn.wait_closed()

    async def _wait_irc_welcome(self, timeout: float = 5) -> None:
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            remaining = max(0.01, deadline - asyncio.get_running_loop().time())
            raw = await self.wait_for_raw(timeout=remaining)
            if raw is None:
                raise RuntimeError("chat auth timeout")
            env = self._decode_irc(raw)
            if env.command in {"001", "376", "GLOBALUSERSTATE"}:
                return

    async def _wait_for_irc_command(self, command: str, timeout: float) -> None:
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            remaining = max(0.01, deadline - asyncio.get_running_loop().time())
            raw = await self.wait_for_raw(timeout=remaining)
            if raw is None:
                raise RuntimeError(f"chat join timeout waiting for {command}")
            env = self._decode_irc(raw)
            if env.command == command:
                return

    def _require_conn(self) -> ClientConnection:
        if self._conn is None:
            raise RuntimeError("websocket is not connected")
        return self._conn

    @staticmethod
    def _decode_json(raw: str) -> dict:
        try:
            payload = json.loads(raw)
        except JSONDecodeError as exc:
            raise RuntimeError(f"invalid JSON chat payload: {raw[:100]}") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("JSON chat payload must be an object")
        return payload

    @staticmethod
    def _decode_irc(raw: str) -> ChatEnvelope:
        line = raw.strip()
        if not line:
            raise RuntimeError("empty irc payload")
        prefix = ""
        if line.startswith(":"):
            prefix, _, line = line[1:].partition(" ")
        trailing = ""
        if " :" in line:
            line, _, trailing = line.partition(" :")
        parts = line.split()
        if not parts:
            raise RuntimeError("invalid irc payload")
        command = parts[0]
        params = parts[1:]
        if trailing:
            params.append(trailing)
        if prefix:
            return ChatEnvelope(command=command, params=params, raw=f":{prefix} {line}")
        return ChatEnvelope(command=command, params=params, raw=raw)

    @staticmethod
    def _nick_from_prefix(raw: str) -> str:
        if not raw.startswith(":"):
            return ""
        prefix = raw[1:].split(" ", 1)[0]
        return prefix.split("!", 1)[0]
