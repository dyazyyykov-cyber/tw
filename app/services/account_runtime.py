from __future__ import annotations

import asyncio
import logging

from app.clients.auth_client import AuthClient
from app.clients.platform_client import PlatformClient
from app.clients.stream_client import StreamClient
from app.config import PlatformConfig
from app.models.account import AccountConfig
from app.models.runtime import AccountRuntimeState
from app.services.chat_service import ChatService
from app.services.presence_service import PresenceService


class AccountRuntime:
    def __init__(
        self, account: AccountConfig, config: PlatformConfig, platform_client: PlatformClient
    ):
        self.account = account
        self.config = config
        self.logger = logging.getLogger(f"account.{account.username}")
        self.state = AccountRuntimeState(username=account.username)
        self.platform_client = platform_client
        self.auth_client = AuthClient(platform_client)
        self.stream_client = StreamClient(platform_client)
        self.presence_service = PresenceService(self.stream_client, config, self.logger)
        self.chat_service = ChatService(config, self.logger)

    async def run(self, stop_event: asyncio.Event) -> None:
        tasks: list[asyncio.Task[None]] = []
        await self.platform_client.open()
        try:
            ok = await self.auth_client.bootstrap()
            if not ok:
                raise RuntimeError(f"Session bootstrap failed for {self.account.username}")

            if self.config.presence.enabled:
                tasks.append(asyncio.create_task(self.presence_service.run(self.state, stop_event)))
            if self.config.chat.enabled:
                tasks.append(
                    asyncio.create_task(self.chat_service.run(self.account, self.state, stop_event))
                )
            if not tasks:
                return

            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            await self.platform_client.close()
