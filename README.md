# Twitch-Protocol-Compatible Runtime (Browserless)

This runtime is intentionally compact, asyncio-first, and browserless. It now tracks Twitch protocol behavior more closely in these exact areas:

- Auth bootstrap: `GET /oauth2/validate` then `POST /oauth2/token` refresh (`grant_type=refresh_token`) with per-account header/cookie/session rebuild.
- GQL is persisted-query based (operation name + hash + variables), not guessed free-form JSON.
- Channel identity resolution uses `GetIDFromLogin` (`data.user.id/login/displayName`).
- Live state resolution uses `VideoPlayerStreamInfoOverlayChannel` (`data.user.stream` + `broadcastSettings`).
- Playback bootstrap calls `PlaybackAccessToken` before watch events.
- Presence emits Twitch-style Spade event payload list with `event=minute-watched` and required properties (`broadcast_id`, `channel_id`, `channel`, `user_id`, `player`, `live`).
- Chat transport is IRC-over-WebSocket first-class (`PASS`, `NICK`, `CAP REQ`, `JOIN`, `PRIVMSG`, `PING/PONG`, NOTICE failure handling, JOIN detection).

## Runtime contract

1. Open one persistent `aiohttp.ClientSession` per account.
2. Validate auth.
3. Refresh and rebuild headers/cookies when needed.
4. Resolve channel with `GetIDFromLogin`.
5. Resolve stream with `VideoPlayerStreamInfoOverlayChannel`.
6. If live, resolve playback token and emit minute-watched Spade event.
7. Maintain IRC chat session with reconnect backoff.

## Local commands

```bash
make install
make test
make mock
make app
make dev
```

## Config you must fill (`platform_config.yaml`)

- `platform.base_http_url`
- `platform.base_ws_url`
- `platform.channel_login`
- `platform.room_name`
- `platform.client_id`
- `platform.endpoints.auth_validate`
- `platform.endpoints.auth_refresh`
- `platform.endpoints.gql`
- `platform.endpoints.spade`
- `platform.gql_operations.get_id_from_login.operation_name`
- `platform.gql_operations.get_id_from_login.sha256_hash`
- `platform.gql_operations.stream_info_overlay_channel.operation_name`
- `platform.gql_operations.stream_info_overlay_channel.sha256_hash`
- `platform.gql_operations.playback_access_token.operation_name`
- `platform.gql_operations.playback_access_token.sha256_hash`
- `auth.mode` (`bearer_token` or `cookie`)
- `auth.header_name` / `auth.token_prefix`
- `auth.cookie_name`
- `auth.username_header_name`
- `auth.device_id_header_name`
- `auth.client_session_header_name`
- `presence.watch_interval_seconds`
- `presence.offline_poll_interval_seconds`
- `chat.join_timeout_seconds`
- `runtime.retry_base_seconds` / `runtime.retry_max_seconds`

## If your clone differs slightly

Edit these files only:

- HTTP/GQL/watch behavior: `app/clients/platform_client.py`
- Presence lifecycle: `app/services/presence_service.py`
- IRC parsing/handshake/replies: `app/clients/chat_client.py`
- Mock HTTP contract: `mock_server/routes.py`
- Mock IRC contract: `mock_server/ws_chat.py`

## Reference alignment

Behavior was aligned to the reference miner’s Twitch-facing semantics for:

- persisted GQL operations (`GetIDFromLogin`, `VideoPlayerStreamInfoOverlayChannel`, `PlaybackAccessToken`),
- `OAuth` authorization header style,
- device/client session headers,
- minute-watched Spade event shape.
