# Twitch-Compatible Presence + Chat Runtime

> Minimal rewrite inspired by concepts in `rdavydov/Twitch-Channel-Points-Miner-v2`, focused only on **multi-account session bootstrap, presence heartbeat, and chat**.

## Note about reference repo access
Network access to GitHub may be blocked in some environments. This repository includes TODO comments only where endpoint naming may require alignment after direct inspection.

## What this project is
A clean, browserless, asyncio-first client for running multiple real Twitch-like accounts concurrently:
- session bootstrap/auth validation
- live channel/stream resolution
- minute-watched heartbeat loop
- websocket chat auth/join/send/receive
- per-account isolation + reconnection

## What was intentionally removed
- channel points, drops, raids, predictions
- bonus clicks and any gamification logic
- webdriver/selenium/playwright/puppeteer/OCR
- third-party integrations (Discord/Telegram/etc)
- broad settings matrix from large automation tools

## Architecture
- `PlatformClient` interface isolates transport behavior.
- `HttpPlatformClient` hits Twitch-compatible HTTP endpoints.
- `MockPlatformClient` enables in-memory tests.
- Each `AccountRuntime` runs independently with `PresenceService` + `ChatService`.
- `Launcher` supervises many accounts and isolates failures.

## Folder structure
- `app/` runtime and services
- `mock_server/` local Twitch-compatible backend simulator
- `tests/` pytest coverage for config, presence, chat, and multi-account behavior

## Config
### `accounts.json`
Contains multiple real account sessions (`username`, `access_token`, optional refresh/cookie/device id, `enabled`).

### `platform_config.yaml`
Contains platform URLs, auth style, heartbeat/retry settings, and canned chat messages.

## Local development
```bash
make install
make test
make mock
# in another shell
make app
```

## Docker compose dev
```bash
make dev
```
Starts both mock server and app.

## Running 2+ real accounts
1. Edit `accounts.json` with real per-account session data.
2. Point `platform.base_http_url` and `platform.base_ws_url` to your backend.
3. Run `python -m app.main --accounts accounts.json --config platform_config.yaml`.

## Where to change endpoint paths for real backend
- `app/clients/platform_client.py`
  - `validate_session()`
  - `resolve_channel()`
  - `resolve_stream()`
  - `send_heartbeat()`
- `app/clients/chat_client.py`
  - websocket message envelope fields for auth/join/send
- `mock_server/routes.py` and `mock_server/ws_chat.py`
  - keep test backend aligned with your production contract

## Troubleshooting
- **401 unauthorized**: verify `Authorization` and `X-Username` formatting.
- **No chat messages**: check WS URL and room name.
- **Reconnect loops**: tune retry fields in `platform_config.yaml`.
