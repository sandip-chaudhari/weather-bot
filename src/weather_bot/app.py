"""HTTP surface: serves the page and the streaming chat endpoint."""

import json
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from weather_bot.chat import Claude, Turn, reply

STATIC_DIR = Path(__file__).parent / "static"


class Coordinates(BaseModel):
    lat: float
    lon: float


class ChatRequest(BaseModel):
    messages: list[Turn]
    coords: Coordinates | None = None


def sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def create_app(*, claude: Claude) -> FastAPI:
    app = FastAPI(title="weather-bot")

    @app.get("/")
    async def page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.post("/chat")
    async def chat(request: ChatRequest) -> StreamingResponse:
        async def events() -> AsyncIterator[str]:
            async for text in reply(claude, request.messages):
                yield sse("delta", {"text": text})
            yield sse("done", {})

        return StreamingResponse(events(), media_type="text/event-stream")

    return app
