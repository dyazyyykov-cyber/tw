from app.clients.platform_client import PlatformClient


class AuthClient:
    def __init__(self, platform_client: PlatformClient):
        self.platform_client = platform_client

    async def bootstrap(self) -> bool:
        return await self.platform_client.bootstrap()
