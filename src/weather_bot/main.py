"""Production entry point: `uvicorn weather_bot.main:app`."""

import os

import anthropic
import httpx

from weather_bot.app import create_app
from weather_bot.claude_api import DEFAULT_MODEL, ClaudeAPI
from weather_bot.weather import OpenMeteo

app = create_app(
    claude=ClaudeAPI(
        anthropic.AsyncAnthropic(),
        model=os.environ.get("WEATHER_BOT_MODEL") or DEFAULT_MODEL,
    ),
    weather=OpenMeteo(httpx.AsyncClient(timeout=10.0)),
)
