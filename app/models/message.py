from datetime import UTC, datetime

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    username: str
    room: str
    text: str = Field(min_length=1)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(tz=UTC))
