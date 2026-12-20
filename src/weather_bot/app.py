"""HTTP surface: serves the page and the streaming chat endpoint."""

import json
import os
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from weather_bot.chat import Claude, Turn, reply
from weather_bot.weather import OpenMeteo

STATIC_DIR = Path(__file__).parent / "static"


class Coordinates(BaseModel):
    lat: float
    lon: float


class ChatRequest(BaseModel):
    turns: list[Turn]
    coords: Coordinates | None = None


def sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def laptop_now() -> datetime:
    """The time on the laptop. In Docker the container's clock is UTC, so TZ names the zone."""
    time_zone = os.environ.get("TZ")
    return datetime.now(ZoneInfo(time_zone)) if time_zone else datetime.now().astimezone()


def create_app(
    *, claude: Claude, weather: OpenMeteo, now: Callable[[], datetime] = laptop_now
) -> FastAPI:
    app = FastAPI(title="weather-bot")

    @app.get("/")
    async def page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.post("/chat")
    async def chat(request: ChatRequest) -> StreamingResponse:
        async def events() -> AsyncIterator[str]:
            async for text in reply(claude, weather, request.turns, now()):
                yield sse("delta", {"text": text})
            yield sse("done", {})

        return StreamingResponse(events(), media_type="text/event-stream")

    return app
