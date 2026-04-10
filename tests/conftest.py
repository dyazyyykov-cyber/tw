import asyncio

import pytest
from aiohttp import web

from mock_server.server import create_app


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
