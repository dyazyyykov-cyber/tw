from __future__ import annotations

import asyncio
import logging

from app.clients.platform_client import HttpPlatformClient
from app.config import PlatformConfig
from app.models.account import AccountConfig
from app.services.account_runtime import AccountRuntime


class Launcher:
    def __init__(self, config: PlatformConfig, accounts: list[AccountConfig]):
        self.config = config
        self.accounts = accounts
        self.logger = logging.getLogger("launcher")
        self._sem = asyncio.Semaphore(config.runtime.concurrent_accounts_limit)

    async def _run_account(self, account: AccountConfig, stop_event: asyncio.Event) -> None:
        async with self._sem:
            client = HttpPlatformClient(
                base_http_url=str(self.config.platform.base_http_url),
                client_id=self.config.platform.client_id,
                account=account,
                auth=self.config.auth,
                endpoints=self.config.platform.endpoints,
                gql_operations=self.config.platform.gql_operations,
            )
            runtime = AccountRuntime(account, self.config, client)
            try:
                await runtime.run(stop_event)
            except Exception as exc:  # noqa: BLE001
                self.logger.exception(
                    "Account runtime crashed: %s", exc, extra={"account": account.username}
                )

    async def run(self, stop_event: asyncio.Event) -> None:
        tasks = [
            asyncio.create_task(self._run_account(account, stop_event)) for account in self.accounts
        ]
        await asyncio.gather(*tasks)
