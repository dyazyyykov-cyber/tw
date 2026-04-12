from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass(slots=True)
class AccountRuntimeState:
    username: str
    connected_chat: bool = False
    live: bool = False
    minute_watched_count: int = 0
    heartbeat_count: int = 0
    last_error: str | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
