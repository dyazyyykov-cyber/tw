from __future__ import annotations

from aiohttp import web

from mock_server.state import MockState

GQL_HASHES = {
    "GetIDFromLogin": "94e82a7b1e3c21e186daa73ee2afc4b8f23bade1fbbff6fe8ac133f50a2f58ca",
    "VideoPlayerStreamInfoOverlayChannel": "198492e0857f6aedead9665c81c5a06d67b25b58034649687124083ff288597d",
    "PlaybackAccessToken": "3093517e37e4f4cb48906155bcd894150aef92617939236d2508f3375ab732ce",
}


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
        {
            "username": username,
            "header_token": header_token,
            "cookie_token": cookie_token,
            "client_session": request.headers.get("Client-Session-Id", ""),
            "device_id": request.headers.get("X-Device-Id", ""),
            "client_version": request.headers.get("Client-Version", ""),
        }
    )
    return state.valid_tokens.get(username) == header_token or state.valid_cookies.get(username) == cookie_token


def _has_required_client_headers(request: web.Request, state: MockState) -> bool:
    return bool(
        request.headers.get("Client-Id")
        and request.headers.get("Client-Session-Id")
        and request.headers.get("X-Device-Id")
        and request.headers.get("Client-Version") == state.required_client_version
    )


async def auth_validate(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    if not _is_authorized(request, state):
        return web.json_response({"status": 401}, status=401)
    username = _username(request)
    channel = state.channels.get(username)
    user_id = channel["id"] if channel else f"u-{username}"
    return web.json_response(
        {
            "client_id": request.headers.get("Client-Id", "mock"),
            "login": username,
            "user_id": user_id,
            "expires_in": 3600,
            "scopes": [],
        }
    )


async def auth_refresh(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    body = await request.post()
    if body.get("grant_type") != "refresh_token":
        return web.json_response({"status": 400}, status=400)
    if body.get("client_id") != request.headers.get("Client-Id"):
        return web.json_response({"status": 400}, status=400)

    access_token = state.refresh_tokens.get(body.get("refresh_token", ""))
    if not access_token:
        return web.json_response({"status": 401}, status=401)

    username = _username(request)
    if username and username in state.valid_tokens:
        state.valid_tokens[username] = access_token

    payload = {
        "access_token": access_token,
        "refresh_token": body.get("refresh_token"),
        "expires_in": 3600,
        "token_type": "bearer",
    }
    if username and username in state.valid_cookies:
        payload["session_cookie"] = state.valid_cookies[username]
    return web.json_response(payload)


def _verify_persisted(body: dict) -> bool:
    op = body.get("operationName", "")
    ext = body.get("extensions", {}).get("persistedQuery", {})
    return ext.get("version") == 1 and ext.get("sha256Hash") == GQL_HASHES.get(op)


async def gql(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    if not _is_authorized(request, state):
        return web.json_response({"errors": [{"message": "unauthorized"}]}, status=401)
    if not _has_required_client_headers(request, state):
        return web.json_response({"errors": [{"message": "missing client headers"}]}, status=400)

    body = await request.json()
    if not _verify_persisted(body):
        return web.json_response({"errors": [{"message": "invalid persisted query"}]}, status=400)

    operation = body.get("operationName")
    variables = body.get("variables", {})

    if operation == "GetIDFromLogin":
        login = variables.get("login", "")
        return web.json_response({"data": {"user": state.channels.get(login)}})

    if operation == "VideoPlayerStreamInfoOverlayChannel":
        login = variables.get("channel", "")
        user = state.channels.get(login)
        if not user:
            return web.json_response({"data": {"user": None}})
        channel_id = user["id"]
        is_live = state.stream_live_by_channel.get(channel_id, False)
        stream = None
        if is_live:
            stream = {
                "id": f"stream-{channel_id}",
                "createdAt": "2026-01-01T00:00:00Z",
                "viewersCount": 123,
            }
        data = {
            "user": {
                "id": channel_id,
                "login": user["login"],
                "displayName": user["displayName"],
                "stream": stream,
                "broadcastSettings": {
                    "title": "Mock Live",
                    "game": {"id": "g-1", "name": "MockGame", "displayName": "MockGame"},
                },
            }
        }
        return web.json_response({"data": data})

    if operation == "PlaybackAccessToken":
        login = variables.get("login", "")
        user = state.channels.get(login)
        token = None
        if user and state.stream_live_by_channel.get(user["id"], False):
            token = {"signature": f"sig-{user['id']}", "value": f"token-{user['id']}"}
        return web.json_response({"data": {"streamPlaybackAccessToken": token}})

    return web.json_response({"errors": [{"message": "unknown operation"}]}, status=400)


async def post_spade(request: web.Request) -> web.Response:
    state: MockState = request.app["state"]
    if not _is_authorized(request, state):
        return web.json_response({"error": "unauthorized"}, status=401)
    if not _has_required_client_headers(request, state):
        return web.json_response({"error": "missing client headers"}, status=400)

    username = _username(request)
    payload = await request.json()
    if not isinstance(payload, list) or not payload:
        return web.json_response({"error": "invalid payload"}, status=400)
    event = payload[0]
    if event.get("event") != "minute-watched":
        return web.json_response({"error": "invalid event"}, status=400)

    props = event.get("properties", {})
    required = {"broadcast_id", "channel", "channel_id", "live", "player", "user_id"}
    if not required.issubset(props.keys()):
        return web.json_response({"error": "missing properties"}, status=400)

    state.minute_watched_events[username] += 1
    state.spade_payloads_by_user[username].append(event)
    return web.json_response({"ok": True, "count": state.minute_watched_events[username]})


async def debug_plain_error(_: web.Request) -> web.Response:
    return web.Response(status=502, text="upstream failed", content_type="text/plain")


async def debug_empty_error(_: web.Request) -> web.Response:
    return web.Response(status=503, body=b"")


def setup_routes(app: web.Application) -> None:
    app.router.add_get("/oauth2/validate", auth_validate)
    app.router.add_post("/oauth2/token", auth_refresh)
    app.router.add_post("/gql", gql)
    app.router.add_post("/spade", post_spade)
    app.router.add_get("/debug/plain-error", debug_plain_error)
    app.router.add_get("/debug/empty-error", debug_empty_error)
