from aiohttp import web

from mock_server.routes import setup_routes
from mock_server.state import build_default_state
from mock_server.ws_chat import ws_chat


def create_app() -> web.Application:
    app = web.Application()
    app["state"] = build_default_state()
    setup_routes(app)
    app.router.add_get("/ws/chat", ws_chat)
    return app


def main() -> None:
    web.run_app(create_app(), host="0.0.0.0", port=8080)


if __name__ == "__main__":
    main()
