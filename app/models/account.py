from pydantic import BaseModel, Field


class AccountConfig(BaseModel):
    username: str = Field(min_length=1)
    access_token: str = Field(min_length=1)
    refresh_token: str | None = None
    session_cookie: str | None = None
    device_id: str | None = None
    enabled: bool = True
