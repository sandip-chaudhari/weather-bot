"""Runs the real app, with a scripted Claude, on a local port for Playwright."""

import socket
import threading
import time
from collections.abc import Iterator

import pytest
import uvicorn

from tests.fakes import FakeOpenMeteo, ScriptedClaude
from weather_bot.app import create_app
from weather_bot.weather import OpenMeteo


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


@pytest.fixture
def claude() -> ScriptedClaude:
    return ScriptedClaude([])


@pytest.fixture
def app_url(claude: ScriptedClaude) -> Iterator[str]:
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(claude=claude, weather=OpenMeteo(FakeOpenMeteo().client())),
            host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    yield f"http://127.0.0.1:{port}"
    claude.resume()  # so a paused reply can't hold the server open after a failed test
    server.should_exit = True
    thread.join()
