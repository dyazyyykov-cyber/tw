from __future__ import annotations

from aiohttp import web

from mock_server.state import MockState


def _username(request: web.Request) -> str:
    return request.headers.get("X-Viewer-Login", "")


def _token_from_headers(request: web.Request) -> str:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("oauth "):
        return auth[6:]
    if auth.lower().startswith("bearer "):
        return auth[7:]
    return auth


def _token_from_cookie(request: web.Request) -> str:
    return request.cookies.get("auth-token", "")


def _is_authorized(request: web.Request, state: MockState) -> bool:
    username = _username(request)
    if not username:
        return False
    header_token = _token_from_headers(request)
    cookie_token = _token_from_cookie(request)
    state.auth_validate_events.append(
        {"username": username, "header_token": header_token, "cookie_token": cookie_token}
    )
    return (
        state.valid_tokens.get(username) == header_token
        or state.valid_cookies.get(username) == cookie_token
    )


async def auth_validate(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    if not _is_authorized(request, state):
        return web.json_response({"status": 401}, status=401)
    return web.json_response({"client_id": request.headers.get("Client-Id", "mock")})


async def auth_refresh(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    body = await request.json()
    access_token = state.refresh_tokens.get(body.get("refresh_token", ""))
    if not access_token:
        return web.json_response({"status": 401}, status=401)

    username = _username(request)
    if username and username in state.valid_tokens:
        state.valid_tokens[username] = access_token
    session_cookie = state.valid_cookies.get(username) if username else None
    payload = {"access_token": access_token, "expires_in": 3600, "token_type": "bearer"}
    if session_cookie:
        payload["session_cookie"] = session_cookie
    return web.json_response(payload)


async def gql(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    if not _is_authorized(request, state):
        return web.json_response({"errors": [{"message": "unauthorized"}]}, status=401)

    body = await request.json()
    operation = body.get("operationName")
    variables = body.get("variables", {})

    if operation == "ChannelShell":
        login = variables.get("login", "")
        channel = state.channels.get(login)
        return web.json_response({"data": {"userOrError": channel}})

    if operation == "PlaybackAccessToken":
        channel_id = variables.get("channelID", "")
        is_live = state.stream_live_by_channel.get(channel_id, False)
        stream = None
        if is_live:
            stream = {
                "id": f"stream-{channel_id}",
                "title": "Mock Live",
                "startedAt": "2026-01-01T00:00:00Z",
                "game": {"name": "MockGame"},
            }
        return web.json_response({"data": {"stream": stream}})

    return web.json_response({"errors": [{"message": "unknown operation"}]}, status=400)


async def post_minute_watched(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    if not _is_authorized(request, state):
        return web.json_response({"error": "unauthorized"}, status=401)
    username = _username(request)
    state.minute_watched_events[username] += 1
    return web.json_response({"ok": True, "count": state.minute_watched_events[username]})


def setup_routes(app: web.Application) -> None:
    app.router.add_get("/oauth2/validate", auth_validate)
    app.router.add_post("/oauth2/token", auth_refresh)
    app.router.add_post("/gql", gql)
    app.router.add_post("/watch/minute-watched", post_minute_watched)
