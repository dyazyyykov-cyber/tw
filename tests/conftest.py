import asyncio
import socket

import pytest
from aiohttp import web

from mock_server.server import create_app


@pytest.fixture
def unused_tcp_port_factory():
    def factory() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return int(s.getsockname()[1])

    return factory


@pytest.fixture
async def running_mock_server(unused_tcp_port_factory):
    app = create_app()
    runner = web.AppRunner(app)
    await runner.setup()
    port = unused_tcp_port_factory()
    site = web.TCPSite(runner, "127.0.0.1", port)
    await site.start()

    yield {"http": f"http://127.0.0.1:{port}", "ws": f"ws://127.0.0.1:{port}/ws/chat", "app": app}

    await runner.cleanup()
    await asyncio.sleep(0)
