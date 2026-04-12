# Twitch-Compatible Multi-Account Watch + Chat Runtime

Browserless, asyncio-first runtime for running many viewer accounts against a Twitch-compatible backend.

## What “Twitch-compatible” means here
This repo models the minimum Twitch-like runtime contract:
- OAuth-style auth validation + refresh.
- GraphQL-style channel/stream resolution.
- Minute-watched presence signaling.
- IRC-over-WebSocket chat behavior (`PASS`, `NICK`, `JOIN`, `PRIVMSG`).
- One isolated runtime + one persistent HTTP session per account.

It intentionally excludes channel points/drops/raids/predictions/browser automation.

## Runtime model
- `Launcher` starts one `AccountRuntime` per enabled account.
- Each `AccountRuntime` owns one `HttpPlatformClient` and one `aiohttp.ClientSession` for full lifecycle.
- Presence and chat run as separate tasks per account.
- Task failures are isolated per account.
- Shutdown is deterministic: cancel tasks, close WS, then close HTTP session.

## Production flow
1. `bootstrap()` validates current account auth (`/oauth2/validate`).
2. If needed, refreshes token (`/oauth2/token`) and re-validates.
3. Resolves channel identity over `/gql` (`ChannelShell`).
4. Resolves current stream over `/gql` (`PlaybackAccessToken`).
5. If live, sends minute-watched events (`/watch/minute-watched`) on interval.
6. Chat loop connects to IRC WS endpoint and handles reconnect/backoff.

## Config files

### `accounts.json`
Per account:
- `username`
- `access_token`
- `refresh_token` (optional)
- `session_cookie` (optional)
- `device_id` (optional)
- `enabled`

### `platform_config.yaml`
Fill these for your real backend:
- `platform.base_http_url`
- `platform.base_ws_url`
- `platform.channel_login`
- `platform.room_name`
- `platform.client_id`
- `platform.endpoints.auth_validate`
- `platform.endpoints.auth_refresh`
- `platform.endpoints.gql`
- `platform.endpoints.watch_event`
- `platform.gql_operations.resolve_channel`
- `platform.gql_operations.resolve_stream`
- `auth.mode`, `auth.header_name`, `auth.token_prefix`, `auth.cookie_name`
- `auth.username_header_name`, `auth.device_id_header_name`
- `presence.watch_interval_seconds`, `presence.offline_poll_interval_seconds`
- `chat.transport_mode`, `chat.join_timeout_seconds`, `chat.send_interval_seconds`
- `runtime.retry_base_seconds`, `runtime.retry_max_seconds`, `runtime.concurrent_accounts_limit`

## If your Twitch clone differs slightly
Edit these focused integration points:
- HTTP/GQL/watch contract: `app/clients/platform_client.py`
- IRC or alternate chat transport behavior: `app/clients/chat_client.py`
- Presence orchestration rules: `app/services/presence_service.py`
- Chat reconnect/send/receive loop: `app/services/chat_service.py`
- Local parity backend: `mock_server/routes.py`, `mock_server/ws_chat.py`

## Local run
```bash
make install
make test
```

Run mock backend + app separately:
```bash
make mock
make app
```

Run together:
```bash
make dev
```
