from __future__ import annotations

from aiohttp import web

from mock_server.state import MockState


def _username(request: web.Request) -> str:
    return request.headers.get("X-Username", "")


def _token_from_headers(request: web.Request) -> str:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:]
    return auth


def _token_from_cookie(request: web.Request) -> str:
    return request.cookies.get("session", "")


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
        return web.json_response({"ok": False}, status=401)
    return web.json_response({"ok": True})


async def auth_refresh(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    body = await request.json()
    refresh_token = body.get("refresh_token", "")
    access_token = state.refresh_tokens.get(refresh_token)
    if not access_token:
        return web.json_response({"ok": False}, status=401)

    username = _username(request)
    if username and username in state.valid_tokens:
        state.valid_tokens[username] = access_token
    session_cookie = state.valid_cookies.get(username) if username else None
    body = {"ok": True, "access_token": access_token}
    if session_cookie:
        body["session_cookie"] = session_cookie
    return web.json_response(body)


async def get_channel(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    if not _is_authorized(request, state):
        return web.json_response({"error": "unauthorized"}, status=401)
    name = request.match_info["channel_name"]
    channel = state.channels.get(name)
    if not channel:
        return web.json_response({"error": "not_found"}, status=404)
    return web.json_response(channel)


async def get_stream(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    if not _is_authorized(request, state):
        return web.json_response({"error": "unauthorized"}, status=401)
    channel_id = request.match_info["channel_id"]
    body = {
        "stream_id": f"stream-{channel_id}",
        "broadcast_id": f"broadcast-{channel_id}",
        "is_live": state.stream_live,
    }
    return web.json_response(body)


async def post_heartbeat(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    if not _is_authorized(request, state):
        return web.json_response({"error": "unauthorized"}, status=401)
    username = _username(request)
    state.heartbeats[username] += 1
    return web.json_response({"ok": True, "count": state.heartbeats[username]})


def setup_routes(app: web.Application) -> None:
    app.router.add_post("/auth/validate", auth_validate)
    app.router.add_post("/auth/refresh", auth_refresh)
    app.router.add_get("/channels/{channel_name}", get_channel)
    app.router.add_get("/streams/{channel_id}", get_stream)
    app.router.add_post("/presence/heartbeat", post_heartbeat)
