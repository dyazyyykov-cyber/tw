from __future__ import annotations

import asyncio
import logging

from app.clients.chat_client import ChatClient, ChatProtocol
from app.config import PlatformConfig
from app.models.account import AccountConfig
from app.models.runtime import AccountRuntimeState
from app.services.message_scheduler import MessageScheduler
from app.utils.backoff import ExponentialBackoff


class ChatService:
    def __init__(self, config: PlatformConfig, logger: logging.Logger):
        self.config = config
        self.logger = logger

    async def run(
        self, account: AccountConfig, state: AccountRuntimeState, stop_event: asyncio.Event
    ) -> None:
        backoff = ExponentialBackoff(
            base_seconds=self.config.runtime.retry_base_seconds,
            max_seconds=self.config.runtime.retry_max_seconds,
        )

        while not stop_event.is_set():
            protocol = ChatProtocol(self.config.chat.protocol)
            chat_token = (
                account.session_cookie
                if self.config.auth.mode == "cookie"
                else account.access_token
            )
            client = ChatClient(
                self.config.platform.base_ws_url, account.username, chat_token, protocol
            )
            outgoing: asyncio.Queue[str | None] = asyncio.Queue(maxsize=100)
            try:
                await client.connect()
                auth_ack = await client.authenticate()
                protocol.validate_auth_ack(auth_ack)
                join_ack = await client.join(self.config.platform.room_name)
                protocol.validate_join_ack(join_ack, self.config.platform.room_name)
                state.connected_chat = True
                backoff.reset()
                await self._run_connected(client, outgoing, stop_event, account.username)
            except Exception as exc:  # noqa: BLE001
                state.connected_chat = False
                state.last_error = str(exc)
                if stop_event.is_set():
                    return
                delay = backoff.next_delay()
                self.logger.warning("Chat loop error; retrying in %.1fs: %s", delay, exc)
                await asyncio.sleep(delay)
            finally:
                state.connected_chat = False
                await client.close()

    async def _enqueue_scheduled_messages(
        self, outgoing: asyncio.Queue[str | None], stop_event: asyncio.Event
    ) -> None:
        scheduler = MessageScheduler(
            self.config.chat.canned_messages,
            self.config.chat.send_interval_seconds,
        )
        async for text in scheduler.run(stop_event):
            await outgoing.put(text)

    async def _sender(
        self, client: ChatClient, outgoing: asyncio.Queue[str | None], stop_event: asyncio.Event
    ) -> None:
        while not stop_event.is_set():
            try:
                text = await asyncio.wait_for(outgoing.get(), timeout=0.5)
            except TimeoutError:
                continue
            if text is None:
                return
            await client.send_message(self.config.platform.room_name, text)

    async def _receiver(self, client: ChatClient, stop_event: asyncio.Event, username: str) -> None:
        while not stop_event.is_set():
            payload = await client.recv_payload(timeout=0.5)
            if payload is None:
                continue
            try:
                msg = client.parse_incoming(payload)
            except RuntimeError as exc:
                self.logger.warning(
                    "Ignoring malformed chat payload for %s: %s",
                    username,
                    exc,
                    extra={"account": username},
                )
                continue
            if msg is not None:
                self.logger.info("chat<%s> %s", msg.username, msg.text, extra={"account": username})

    async def _run_connected(
        self,
        client: ChatClient,
        outgoing: asyncio.Queue[str | None],
        stop_event: asyncio.Event,
        username: str,
    ) -> None:
        producer_task = asyncio.create_task(self._enqueue_scheduled_messages(outgoing, stop_event))
        sender_task = asyncio.create_task(self._sender(client, outgoing, stop_event))
        receiver_task = asyncio.create_task(self._receiver(client, stop_event, username))
        stop_task = asyncio.create_task(stop_event.wait())
        tasks = [producer_task, sender_task, receiver_task, stop_task]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            if stop_task in done:
                return
            for task in done:
                if task is stop_task:
                    continue
                exc = task.exception()
                if exc:
                    raise exc
        finally:
            stop_task.cancel()
            try:
                outgoing.put_nowait(None)
            except asyncio.QueueFull:
                pass
            for task in [producer_task, sender_task, receiver_task]:
                if not task.done():
                    task.cancel()
            await asyncio.gather(
                producer_task,
                sender_task,
                receiver_task,
                stop_task,
                return_exceptions=True,
            )
