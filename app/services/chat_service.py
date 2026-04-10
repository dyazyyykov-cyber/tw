from __future__ import annotations

import asyncio
import logging

from app.clients.chat_client import ChatClient
from app.config import PlatformConfig
from app.models.account import AccountConfig
from app.models.runtime import AccountRuntimeState
from app.services.message_scheduler import MessageScheduler
from app.utils.backoff import ExponentialBackoff


class ChatService:
    def __init__(self, config: PlatformConfig, logger: logging.Logger):
        self.config = config
        self.logger = logger

    async def run(self, account: AccountConfig, state: AccountRuntimeState, stop_event: asyncio.Event) -> None:
        backoff = ExponentialBackoff(
            base_seconds=self.config.runtime.retry_base_seconds,
            max_seconds=self.config.runtime.retry_max_seconds,
        )

        while not stop_event.is_set():
            client = ChatClient(self.config.platform.base_ws_url, account.username, account.access_token)
            try:
                await client.connect()
                ack = await client.wait_for_ack()
                if ack.get("type") != "auth_ok":
                    raise RuntimeError("chat auth failed")
                await client.join(self.config.platform.room_name)
                state.connected_chat = True
                backoff.reset()

                scheduler = MessageScheduler(
                    self.config.chat.canned_messages,
                    self.config.chat.send_interval_seconds,
                )
                sender_task = asyncio.create_task(self._sender(client, scheduler, stop_event))
                receiver_task = asyncio.create_task(self._receiver(client, stop_event, account.username))
                done, pending = await asyncio.wait(
                    [sender_task, receiver_task], return_when=asyncio.FIRST_EXCEPTION
                )
                for task in pending:
                    task.cancel()
                for task in done:
                    if err := task.exception():
                        raise err
            except Exception as exc:  # noqa: BLE001
                state.connected_chat = False
                state.last_error = str(exc)
                delay = backoff.next_delay()
                self.logger.warning(
                    "Chat loop error; retrying in %.1fs: %s",
                    delay,
                    exc,
                    extra={"account": account.username},
                )
                await asyncio.sleep(delay)
            finally:
                await client.close()

    async def _sender(self, client: ChatClient, scheduler: MessageScheduler, stop_event: asyncio.Event) -> None:
        async for text in scheduler.run(stop_event):
            await client.send_message(self.config.platform.room_name, text)

    async def _receiver(self, client: ChatClient, stop_event: asyncio.Event, username: str) -> None:
        async for payload in client.receive():
            msg = ChatClient.parse_incoming(payload)
            if msg is not None:
                self.logger.info("chat<%s> %s", msg.username, msg.text, extra={"account": username})
            if stop_event.is_set():
                return
