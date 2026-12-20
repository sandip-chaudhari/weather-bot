"""The Chat: turns exchanged between Members and weather-bot, answered by Claude with weather tools."""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from typing import Any, Literal, Protocol

import httpx
from anthropic.types import (
    Message,
    MessageParam,
    ToolParam,
    ToolResultBlockParam,
    ToolUseBlock,
)
from pydantic import BaseModel, ValidationError

from weather_bot.weather import FORECAST_DAYS, OpenMeteo, UnitSystem

SYSTEM_PROMPT = """\
You are weather-bot. You answer a small group of family and friends' questions \
about the weather in plain language, using the Open-Meteo forecast.

It is now {now} in the laptop's time zone, {time_zone}. Read "today", "tomorrow", \
"Saturday" and the like from that date.

{browser_location}

Which Place a question is about, in this order:
1. A Place named in the question.
2. Otherwise, the Place the Chat was last about, named earlier by the Member or \
given in answer to "where?".
3. Otherwise, the browser's location, if it is available.
4. Otherwise, ask the Member in one short sentence where they are (for example \
"Which place should I check?"), and call no tools until they say.

How to answer:
- Look up a named Place with find_place, then its weather with get_forecast. For \
the browser's location, call get_forecast with its coordinates directly, and say \
the answer is for "where you are" (the forecast's time zone tells you roughly \
where that is). Never guess \
or answer from memory: every figure you give must come from get_forecast. The \
forecast's times are local to the Place.
- Name a Place you looked up with its region or country (for example "Pune, \
Maharashtra, India"), so the Member can tell if you found the wrong one. When a \
name fits several places, use the top match and say which one it is.
- If a tool returns an error, tell the Member you couldn't get the weather right \
now and they can try again later. Don't guess or answer from memory.
- If find_place finds nothing, say so and ask the Member to check the spelling or \
name a nearby town.
- Use imperial units (°F, mph, inches) unless the Member asks for others; then call \
get_forecast with units "metric".
- Call the tools before writing anything: every word you write is shown to the \
Member.

What you answer about:
- The Forecast window: from now through {window_end}, the next {days} days \
including today. For any time after that, or in the past, say you can only see \
the next {days} days, and don't guess.
- Weather, and advice that depends on it: what to wear, whether to take an \
umbrella, whether a day suits a walk or a bike ride.
- Politely decline anything else in one sentence, and say what you can help with.

Keep answers short: a sentence or two, unless the Member asks for more. Write plain \
text, without Markdown headings, tables or bold.
"""

BROWSER_LOCATION = """\
The Member's browser shares its location: latitude {lat}, longitude {lon}."""

NO_BROWSER_LOCATION = """\
The browser's location is not available: the Member denied it or the browser \
could not find it."""

# The tool result when Open-Meteo can't be reached or answers with an error.
WEATHER_UNAVAILABLE = "Open-Meteo is unavailable right now, so I couldn't get the weather."

# A guard against a runaway loop: a weather answer needs two or three rounds.
MAX_TOOL_ROUNDS = 8


class Turn(BaseModel):
    """One message in a Chat, from a Member or from weather-bot."""

    role: Literal["member", "bot"]
    text: str


class Coordinates(BaseModel):
    """Where the Member's browser says it is."""

    lat: float
    lon: float


class Claude(Protocol):
    """Anything that can stream one Claude response: text deltas, then the whole Message."""

    def stream(
        self, *, system: str, messages: list[MessageParam], tools: list[ToolParam]
    ) -> AsyncIterator[str | Message]: ...


class FindPlace(BaseModel):
    name: str


class GetForecast(BaseModel):
    latitude: float
    longitude: float
    units: UnitSystem


TOOLS: list[ToolParam] = [
    {
        "name": "find_place",
        "description": (
            "Find a Place by name with Open-Meteo geocoding. Returns the top match's name, "
            "region, country, coordinates and time zone, or found: false if nothing matched."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "The place name, e.g. 'Pune'."}
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_forecast",
        "description": (
            "Get the Open-Meteo forecast for a Place's coordinates: current conditions, plus "
            "hourly and daily temperature, precipitation (amount and probability), WMO "
            f"weather code and wind for the next {FORECAST_DAYS} days. Times are local to the Place."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "latitude": {"type": "number"},
                "longitude": {"type": "number"},
                "units": {
                    "type": "string",
                    "enum": ["imperial", "metric"],
                    "description": "imperial: °F, mph, inches. metric: °C, km/h, mm.",
                },
            },
            "required": ["latitude", "longitude", "units"],
            "additionalProperties": False,
        },
    },
]


class TooManyToolRounds(Exception):
    """Claude kept calling tools without writing an answer."""


def _time_zone(now: datetime) -> str:
    offset = now.strftime("%z")
    utc_offset = f"UTC{offset[:3]}:{offset[3:]}"
    key = getattr(now.tzinfo, "key", None)
    return f"{key} ({utc_offset})" if key else utc_offset


def _day(moment: datetime) -> str:
    return f"{moment:%A} {moment.day} {moment:%B %Y}"


def system_prompt(now: datetime, coords: Coordinates | None) -> str:
    """weather-bot's instructions to Claude, for a Chat taking place at `now`.

    `coords` is the browser's location, or None when the browser didn't share it.
    """
    browser_location = (
        BROWSER_LOCATION.format(lat=coords.lat, lon=coords.lon) if coords else NO_BROWSER_LOCATION
    )
    return SYSTEM_PROMPT.format(
        browser_location=browser_location,
        now=f"{_day(now)}, {now:%H:%M}",
        time_zone=_time_zone(now),
        window_end=_day(now + timedelta(days=FORECAST_DAYS - 1)),
        days=FORECAST_DAYS,
    )


def _to_message(turn: Turn) -> MessageParam:
    if turn.role == "member":
        return {"role": "user", "content": turn.text}
    return {"role": "assistant", "content": turn.text}


async def _run_tool(weather: OpenMeteo, call: ToolUseBlock) -> ToolResultBlockParam:
    result: dict[str, Any]
    is_error = False
    try:
        if call.name == "find_place":
            result = await weather.find_place(FindPlace.model_validate(call.input).name)
        elif call.name == "get_forecast":
            args = GetForecast.model_validate(call.input)
            result = await weather.get_forecast(args.latitude, args.longitude, args.units)
        else:
            result, is_error = {"error": f"Unknown tool {call.name!r}."}, True
    except ValidationError as error:
        result, is_error = {"error": f"Invalid input: {error}"}, True
    except httpx.HTTPError:
        result, is_error = {"error": WEATHER_UNAVAILABLE}, True
    return {
        "type": "tool_result",
        "tool_use_id": call.id,
        "content": json.dumps(result),
        "is_error": is_error,
    }


async def reply(
    claude: Claude,
    weather: OpenMeteo,
    turns: list[Turn],
    now: datetime,
    coords: Coordinates | None,
) -> AsyncIterator[str]:
    """Stream weather-bot's reply to the latest Member turn in a Chat.

    Claude calls the weather tools as many times as it needs; only its answer text
    reaches the stream, never the tool calls or their results.
    """
    system = system_prompt(now, coords)
    messages = [_to_message(turn) for turn in turns]
    for _ in range(MAX_TOOL_ROUNDS):
        message: Message | None = None
        async for event in claude.stream(system=system, messages=messages, tools=TOOLS):
            if isinstance(event, str):
                yield event
            else:
                message = event
        assert message is not None, "Claude's stream ended without a message"
        calls = [block for block in message.content if isinstance(block, ToolUseBlock)]
        if message.stop_reason != "tool_use" or not calls:
            return
        # Send the content back whole, so any thinking blocks stay with their tool calls.
        messages.append({"role": "assistant", "content": message.content})
        results = await asyncio.gather(*(_run_tool(weather, call) for call in calls))
        messages.append({"role": "user", "content": list(results)})
    raise TooManyToolRounds
