from app.models.account import AccountConfig


class SessionStore:
    """Placeholder for persisted token refresh/cookie updates."""

    def __init__(self) -> None:
        self._sessions: dict[str, AccountConfig] = {}

    def put(self, account: AccountConfig) -> None:
        self._sessions[account.username] = account

    def get(self, username: str) -> AccountConfig | None:
        return self._sessions.get(username)
