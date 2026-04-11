from app.clients.platform_client import PlatformClient
from app.models.stream import ChannelInfo, StreamInfo


class StreamClient:
    def __init__(self, platform_client: PlatformClient):
        self.platform_client = platform_client

    async def resolve_channel(self, channel_name: str, room_name: str) -> ChannelInfo:
        return await self.platform_client.resolve_channel(channel_name, room_name)

    async def resolve_stream(self, channel_id: str) -> StreamInfo:
        return await self.platform_client.resolve_stream(channel_id)

    async def heartbeat(self, channel: ChannelInfo, stream: StreamInfo) -> dict:
        return await self.platform_client.send_heartbeat(channel, stream)
