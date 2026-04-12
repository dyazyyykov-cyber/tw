from app.clients.platform_client import PlatformClient
from app.models.stream import ChannelInfo, StreamInfo


class StreamClient:
    def __init__(self, platform_client: PlatformClient):
        self.platform_client = platform_client

    async def resolve_channel(self, channel_login: str) -> ChannelInfo:
        return await self.platform_client.resolve_channel(channel_login)

    async def resolve_stream(self, channel: ChannelInfo) -> StreamInfo:
        return await self.platform_client.resolve_stream(channel)

    async def minute_watched(self, channel: ChannelInfo, stream: StreamInfo) -> dict:
        return await self.platform_client.send_minute_watched(channel, stream)
