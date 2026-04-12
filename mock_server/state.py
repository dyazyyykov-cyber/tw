from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class MockState:
    valid_tokens: dict[str, str] = field(default_factory=dict)
    valid_cookies: dict[str, str] = field(default_factory=dict)
    refresh_tokens: dict[str, str] = field(default_factory=dict)
    channels: dict[str, dict] = field(default_factory=dict)
    stream_live_by_channel: dict[str, bool] = field(default_factory=dict)
    minute_watched_events: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    room_members: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    chat_messages: list[dict] = field(default_factory=list)
    ws_connections_opened: int = 0
    ws_connections_closed: int = 0
    fail_join_attempts_by_user: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    force_reconnect_once_by_user: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    auth_validate_events: list[dict[str, str]] = field(default_factory=list)
    spade_payloads_by_user: dict[str, list[dict]] = field(default_factory=lambda: defaultdict(list))
    required_client_version: str = "stable"


def build_default_state() -> MockState:
    state = MockState()
    state.valid_tokens = {
        "viewer01": "token-1",
        "viewer02": "token-2",
        "viewer03": "token-3",
    }
    state.valid_cookies = {
        "viewer01": "cookie-1",
        "viewer02": "cookie-2",
        "viewer03": "cookie-3",
    }
    state.refresh_tokens = {
        "refresh-1": "token-1",
        "refresh-2": "token-2",
    }
    state.channels = {
        "demo_channel": {
            "id": "channel-demo-1",
            "login": "demo_channel",
            "displayName": "DemoChannel",
        },
        "viewer01": {"id": "u-01", "login": "viewer01", "displayName": "viewer01"},
        "viewer02": {"id": "u-02", "login": "viewer02", "displayName": "viewer02"},
        "viewer03": {"id": "u-03", "login": "viewer03", "displayName": "viewer03"},
    }
    state.stream_live_by_channel = {"channel-demo-1": True}
    return state
