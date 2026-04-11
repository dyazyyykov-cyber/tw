# Twitch-Compatible Presence + Chat Runtime

Browserless, asyncio-first, multi-account runtime for Twitch-compatible platforms.

## What it does
- Runs many accounts concurrently with strict per-account isolation.
- Bootstraps sessions over HTTP using token or cookie auth.
- Resolves channel + stream metadata.
- Sends minute-watched style heartbeats.
- Connects websocket chat (auth/join/send/receive).
- Auto-reconnects for presence and chat loops.
- Ships with a local mock backend + tests + docker-compose flow.

## Architecture

### Runtime model
- `Launcher` creates one `AccountRuntime` per enabled account.
- `AccountRuntime` owns one `HttpPlatformClient` with one persistent `aiohttp.ClientSession`.
- Presence and chat loops run concurrently per account.
- One account failure is logged and isolated from others.
- Runtime shutdown is deterministic: stop signal cancels/joins account tasks, closes websocket chat, and closes per-account HTTP session.

### Boundaries
- `app/clients/platform_client.py` contains all HTTP contract wiring:
  - auth bootstrap/refresh/validate
  - channel lookup
  - stream lookup
  - heartbeat post
- `app/clients/chat_client.py` isolates chat frame encoding/decoding via `ChatProtocol`.
- `mock_server/` mirrors the same contract for local testing.

### Chat protocol behavior
- Chat protocol framing is fully configurable via `chat.protocol` (field names + type names).
- Auth ACK is validated explicitly (`auth_ok_type`).
- Join ACK is validated explicitly (`join_ok_type` + room match).
- Malformed auth/join responses raise clear runtime errors and trigger reconnect.
- Incoming non-message payloads are ignored; malformed message payloads are logged defensively.

## Config

### `accounts.json`
Each account supports:
- `username`
- `access_token`
- `refresh_token` (optional)
- `session_cookie` (optional)
- `device_id` (optional)
- `enabled`

### `platform_config.yaml`
Key sections:
- `platform.endpoints`: all HTTP endpoint paths.
- `auth`: mode/header/prefix/cookie behavior (`bearer_token` and `cookie` supported).
- `presence`: heartbeat intervals and offline behavior.
- `chat.protocol`: websocket field names + message type names.
- `runtime`: concurrency + reconnect backoff.

## Auth + session lifecycle
- Each account keeps its own persistent `aiohttp` session for the full runtime lifecycle (`open()` to `close()`).
- Bootstrap sequence:
  1. validate current auth;
  2. on failure, try refresh token if available;
  3. update access token and optional session cookie from refresh response;
  4. re-validate with refreshed auth state.
- Cookie mode reuses per-account cookie jar and websocket token source from `session_cookie`.

## Local run

```bash
make install
make test
```

Start mock server:
```bash
make mock
```

Start app in another shell:
```bash
make app
```

## Docker compose

```bash
make dev
```

Starts both mock server and app.

## Multi-account flow
1. Add real sessions to `accounts.json`.
2. Point `platform.base_http_url` / `platform.base_ws_url` at your backend.
3. Tune endpoint paths and chat protocol fields in `platform_config.yaml`.
4. Run `python -m app.main --accounts accounts.json --config platform_config.yaml`.

## Files to edit when wiring a real backend
- HTTP contracts: `app/clients/platform_client.py`
- Chat frame mapping: `app/clients/chat_client.py`
- Environment values: `platform_config.yaml`
- Chat runtime + shutdown behavior: `app/services/chat_service.py`
- Account lifecycle orchestration: `app/services/account_runtime.py`
- Local parity tests/mock API: `mock_server/routes.py`, `mock_server/ws_chat.py`, `tests/`

## Notes
- No browser automation, Selenium, Playwright, Puppeteer, OCR, points, raids, drops, or gamification features are included.
- Designed for lightweight long-running runtime behavior and easy endpoint adaptation.
