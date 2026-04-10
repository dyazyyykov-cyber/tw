from pydantic import BaseModel


class ChannelInfo(BaseModel):
    channel_id: str
    channel_name: str
    room_name: str


class StreamInfo(BaseModel):
    stream_id: str
    broadcast_id: str
    is_live: bool
