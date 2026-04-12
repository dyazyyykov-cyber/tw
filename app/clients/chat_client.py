from __future__ import annotations

import asyncio
import json
from collections import deque
from dataclasses import dataclass
from json import JSONDecodeError

import websockets
from websockets.asyncio.client import ClientConnection

from app.models.message import ChatMessage


@dataclass(slots=True)
class ChatEnvelope:
    tags: dict[str, str]
    prefix: str | None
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
        self._pending_irc: deque[ChatEnvelope] = deque()

    async def connect(self) -> None:
        self._conn = await websockets.connect(self.ws_url)

    async def authenticate(self) -> None:
        conn = self._require_conn()
        if self.transport_mode == "irc_ws":
            await conn.send(f"PASS oauth:{self.token}\r\n")
            await conn.send(f"NICK {self.username}\r\n")
            await conn.send("CAP REQ :twitch.tv/tags twitch.tv/commands\r\n")
            await self._wait_irc_auth_result()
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
            await self._wait_for_irc_join(room, timeout=timeout)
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
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                return None
            raw = await self.wait_for_raw(timeout=remaining)
            if raw is None:
                return None
            if self.transport_mode == "irc_ws":
                messages = self._decode_irc_messages(raw)
                for env in messages:
                    control = await self._handle_irc_control(env)
                    if control is not None:
                        continue
                    if env.command != "PRIVMSG" or len(env.params) < 2:
                        continue
                    room = env.params[0].lstrip("#")
                    return ChatMessage(
                        username=self._nick_from_prefix(env.prefix), room=room, text=env.params[1]
                    )
                continue

            payload = self._decode_json(raw)
            if payload.get("type") != "message":
                continue
            return ChatMessage(
                username=str(payload.get("username", "")),
                room=str(payload.get("room", "")),
                text=str(payload.get("text", "")),
            )

    async def wait_for_raw(self, timeout: float = 5) -> str | None:
        conn = self._require_conn()
        try:
            return await asyncio.wait_for(conn.recv(), timeout=timeout)
        except asyncio.TimeoutError:
            return None

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            await self._conn.wait_closed()
            self._conn = None

    async def _wait_irc_auth_result(self, timeout: float = 5) -> None:
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise RuntimeError("chat auth timeout")
            raw = await self.wait_for_raw(timeout=remaining)
            if raw is None:
                raise RuntimeError("chat auth timeout")
            for env in self._decode_irc_messages(raw):
                if env.command == "NOTICE":
                    msg = env.params[-1] if env.params else ""
                    lowered = msg.lower()
                    if any(
                        marker in lowered
                        for marker in ["authentication failed", "improperly formatted auth", "login authentication failed"]
                    ):
                        raise RuntimeError(f"chat auth failed: {msg}")
                if env.command in {"001", "376", "GLOBALUSERSTATE"}:
                    return
                if env.command == "RECONNECT":
                    raise RuntimeError("chat reconnect requested during auth")
                await self._handle_irc_control(env)

    async def _wait_for_irc_join(self, room: str, timeout: float) -> None:
        deadline = asyncio.get_running_loop().time() + timeout
        room_name = room.lower()
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise RuntimeError("chat join timeout")
            raw = await self.wait_for_raw(timeout=remaining)
            if raw is None:
                raise RuntimeError("chat join timeout")
            for env in self._decode_irc_messages(raw):
                if env.command == "NOTICE":
                    msg = env.params[-1] if env.params else ""
                    lowered = msg.lower()
                    if any(
                        marker in lowered
                        for marker in [
                            "login authentication failed",
                            "no such channel",
                            "msg_room_not_found",
                            "msg_channel_suspended",
                        ]
                    ):
                        raise RuntimeError(f"chat join failed: {msg}")
                if env.command == "RECONNECT":
                    raise RuntimeError("chat reconnect requested")
                if env.command == "JOIN" and env.params and env.params[0].lstrip("#").lower() == room_name:
                    return
                await self._handle_irc_control(env)

    async def _handle_irc_control(self, env: ChatEnvelope) -> bool | None:
        if env.command == "PING":
            conn = self._require_conn()
            nonce = env.params[-1] if env.params else "tmi.twitch.tv"
            await conn.send(f"PONG :{nonce}\r\n")
            return True
        if env.command == "RECONNECT":
            raise RuntimeError("chat reconnect requested")
        return None

    def _require_conn(self) -> ClientConnection:
        if self._conn is None:
            raise RuntimeError("websocket is not connected")
        return self._conn

    @staticmethod
    def _decode_json(raw: str | None) -> dict:
        if raw is None:
            raise RuntimeError("chat response timeout")
        try:
            payload = json.loads(raw)
        except JSONDecodeError as exc:
            raise RuntimeError(f"invalid JSON chat payload: {raw[:100]}") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("JSON chat payload must be an object")
        return payload

    @classmethod
    def _decode_irc_messages(cls, raw: str) -> list[ChatEnvelope]:
        lines = [line for line in raw.split("\r\n") if line.strip()]
        decoded: list[ChatEnvelope] = []
        for line in lines:
            try:
                decoded.append(cls._decode_irc(line + "\r\n"))
            except RuntimeError:
                continue
        return decoded

    @staticmethod
    def _decode_irc(raw: str) -> ChatEnvelope:
        line = raw.strip("\r\n")
        if not line:
            raise RuntimeError("empty irc payload")

        tags: dict[str, str] = {}
        prefix: str | None = None

        if line.startswith("@"):
            raw_tags, _, line = line.partition(" ")
            for entry in raw_tags[1:].split(";"):
                key, _, value = entry.partition("=")
                tags[key] = value

        if line.startswith(":"):
            prefix, _, line = line[1:].partition(" ")

        trailing: str | None = None
        if " :" in line:
            line, _, trailing = line.partition(" :")

        parts = [p for p in line.split(" ") if p]
        if not parts:
            raise RuntimeError("invalid irc payload")
        command = parts[0]
        params = parts[1:]
        if trailing is not None:
            params.append(trailing)

        return ChatEnvelope(tags=tags, prefix=prefix, command=command, params=params, raw=raw)

    @staticmethod
    def _nick_from_prefix(prefix: str | None) -> str:
        if not prefix:
            return ""
        return prefix.split("!", 1)[0]
