import socket
import sys
import threading
from pathlib import Path

import pytest
from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mock_server.server import create_app


@pytest.fixture
def unused_tcp_port_factory():
    def factory() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return int(s.getsockname()[1])

    return factory


@pytest.fixture
def running_mock_server(unused_tcp_port_factory):
    port = unused_tcp_port_factory()
    ready = threading.Event()
    stop = threading.Event()
    shared: dict[str, object] = {}

    def worker() -> None:
        import asyncio

        async def run() -> None:
            app = create_app()
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, "127.0.0.1", port)
            await site.start()
            shared["app"] = app
            ready.set()
            while not stop.is_set():
                await asyncio.sleep(0.05)
            await runner.cleanup()

        asyncio.run(run())

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    ready.wait(timeout=5)

    yield {"http": f"http://127.0.0.1:{port}", "ws": f"ws://127.0.0.1:{port}/ws/chat", "app": shared["app"]}

    stop.set()
    thread.join(timeout=5)
