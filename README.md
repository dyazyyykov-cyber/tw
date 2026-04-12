# Exact Twitch-Protocol Runtime (Browserless, Multi-Account)

This repository is a compact, asyncio-first runtime for an **exact Twitch-compatible clone backend**.
It keeps one isolated runtime per account, one persistent HTTP session per account, and IRC-over-WebSocket chat.

## Implemented protocol contract

### 1) Auth bootstrap and refresh
- `GET /oauth2/validate` is the first auth source-of-truth.
- If validate fails, runtime uses `POST /oauth2/token` with form payload:
  - `grant_type=refresh_token`
  - `refresh_token=<account refresh token>`
  - `client_id=<platform client id>`
- After refresh, access token and cookie state are rebuilt on the existing account session.
- Validation is mode-aware:
  - `bearer_token` mode requires `access_token` or `refresh_token`
  - `cookie` mode requires `session_cookie`

### 2) Required request headers
Per account session runtime sends Twitch-style headers on every HTTP request:
- `Authorization: OAuth <access_token>` (bearer mode)
- `Client-Id`
- `X-Viewer-Login`
- `X-Device-Id`
- `Client-Session-Id`
- `Client-Version`
- `User-Agent`

`Client-Session-Id` and `X-Device-Id` are generated once per account runtime and reused across validate/GQL/spade.

### 3) Persisted-query GQL flow
GQL is persisted-query only (operation + hash + variables):
- `GetIDFromLogin`
- `VideoPlayerStreamInfoOverlayChannel`
- `PlaybackAccessToken`

Channel and stream parsing is typed and strict enough for production behavior:
- channel: `id/login/displayName`
- stream: `stream.id`, `broadcastSettings.title`, `broadcastSettings.game`, `stream.createdAt`, `stream.viewersCount`
- offline is modeled as `user.stream == null`

### 4) Playback bootstrap + watch presence
Before minute-watched emission runtime resolves and caches `PlaybackAccessToken` for the target channel.
Spade payload is sent as list with Twitch event shape:
- `event: minute-watched`
- required properties: `broadcast_id`, `channel`, `channel_id`, `live`, `player`, `user_id`
- optional game properties when available: `game`, `game_id`

If GQL/spade receives `401`, the same account runtime performs refresh and retries once on its persistent session.
HTTP response parsing is robust to JSON and non-JSON responses (plain text, HTML, and empty bodies) so status/error diagnostics are preserved.

### 5) IRC-over-WebSocket chat behavior
- handshake: `PASS`, `NICK`, `CAP REQ`
- auth success detection: `001`, `376`, `GLOBALUSERSTATE`
- auth/join failure detection via NOTICE patterns
- JOIN ack detection via IRC `JOIN`
- `PRIVMSG` send/parse
- `PING` -> `PONG`
- parser supports IRC tags/prefix/trailing params
- parser tolerates malformed lines and multi-line frames
- `RECONNECT` is surfaced as reconnect-triggering runtime error

### 6) Runtime lifecycle guarantees
- one account = one runtime
- one persistent aiohttp session per account
- per-account chat reconnect backoff
- deterministic shutdown: task cancellation + websocket close + HTTP close
- stop-aware timers for presence, reconnect backoff, and chat scheduler (no long sleep lag on shutdown)
- account isolation (auth/session state stays per account)

## Mock backend
`mock_server/` mirrors production contract:
- validate + refresh behavior
- persisted query hash enforcement
- exact channel/stream/playback response shapes
- client header requirements (`Client-Session-Id`, `X-Device-Id`, `Client-Version`)
- spade minute-watched payload validation
- IRC auth/join/privmsg/ping behavior

## Local commands
```bash
make test
make mock
make app
make dev
```

If your environment has package index access you can also run:
```bash
python -m pip install -e ".[dev]"
```

## Required config fields to fill (`platform_config.yaml`)
- `platform.base_http_url`
- `platform.base_ws_url`
- `platform.channel_login`
- `platform.room_name`
- `platform.client_id`
- `platform.endpoints.{auth_validate,auth_refresh,gql,spade}`
- `platform.gql_operations.*.{operation_name,sha256_hash}`
- `auth.mode`
- `auth.header_name`
- `auth.token_prefix`
- `auth.cookie_name`
- `auth.username_header_name`
- `auth.device_id_header_name`
- `auth.client_session_header_name`
- `auth.client_version_header_name`
- `auth.client_version`
- `auth.user_agent`

And in each account object (`accounts.json`):
- `username`
- `access_token` (or `refresh_token`) in bearer mode
- `session_cookie` in cookie mode
- optional: `refresh_token`, `device_id`, `enabled`

## If your clone differs slightly
Edit only these files:
- HTTP/GQL/watch semantics: `app/clients/platform_client.py` (`_base_headers`, `bootstrap`, `_request_json`, `_run_gql`, `resolve_stream`, `send_minute_watched`)
- presence loop semantics: `app/services/presence_service.py`
- IRC transport/parser semantics: `app/clients/chat_client.py` (`authenticate`, `join`, `recv_message`, `_decode_irc_messages`)
- mock HTTP contract: `mock_server/routes.py`
- mock IRC contract: `mock_server/ws_chat.py`
