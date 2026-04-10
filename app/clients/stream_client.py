from app.clients.platform_client import PlatformClient
from app.models.account import AccountConfig
from app.models.stream import ChannelInfo, StreamInfo


class StreamClient:
    def __init__(self, platform_client: PlatformClient):
        self.platform_client = platform_client

    async def resolve_channel(self, account: AccountConfig, channel_name: str, room_name: str) -> ChannelInfo:
        return await self.platform_client.resolve_channel(account, channel_name, room_name)

    async def resolve_stream(self, account: AccountConfig, channel_id: str) -> StreamInfo:
        return await self.platform_client.resolve_stream(account, channel_id)

    async def heartbeat(self, account: AccountConfig, channel: ChannelInfo, stream: StreamInfo) -> dict:
        return await self.platform_client.send_heartbeat(account, channel, stream)
