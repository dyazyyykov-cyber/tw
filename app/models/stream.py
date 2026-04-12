from pydantic import BaseModel


class ChannelInfo(BaseModel):
    broadcaster_id: str
    channel_login: str
    display_name: str
    chat_room_id: str


class StreamInfo(BaseModel):
    stream_id: str | None
    broadcast_id: str | None = None
    is_live: bool
    channel_id: str | None = None
    title: str | None = None
    game_id: str | None = None
    game_name: str | None = None
    started_at: str | None = None
    viewers_count: int | None = None


class PlaybackAccessToken(BaseModel):
    signature: str
    value: str


class ViewerIdentity(BaseModel):
    login: str
    user_id: str
