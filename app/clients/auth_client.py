from app.clients.platform_client import PlatformClient
from app.models.account import AccountConfig


class AuthClient:
    def __init__(self, platform_client: PlatformClient):
        self.platform_client = platform_client

    async def bootstrap(self, account: AccountConfig) -> bool:
        return await self.platform_client.validate_session(account)
