"""Run the real app in a background uvicorn server for Playwright tests."""

import socket
import threading
import time

import pytest

pytest.importorskip("playwright")

import uvicorn  # noqa: E402

from app.main import create_app  # noqa: E402
from tests.conftest import DATA  # noqa: E402


@pytest.fixture(scope="session")
def base_url():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    server = uvicorn.Server(uvicorn.Config(create_app(DATA), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def browser_context_args(browser_context_args):
    return {**browser_context_args, "accept_downloads": True}
