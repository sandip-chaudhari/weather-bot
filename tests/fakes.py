"""Test doubles that stand in for Claude and Open-Meteo behind the chat endpoint."""

import asyncio
import copy
import json
import threading
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx
from anthropic.types import (
    ContentBlock,
    Message,
    MessageParam,
    StopReason,
    TextBlock,
    ToolParam,
    ToolResultBlockParam,
    ToolUseBlock,
    Usage,
)

from weather_bot.weather import FORECAST_URL, GEOCODING_URL


@dataclass
class ToolCall:
    """A tool call the scripted Claude makes."""

    name: str
    input: dict[str, object]


@dataclass
class ClaudeRequest:
    """What weather-bot sent to Claude in one request."""

    system: str
    messages: list[MessageParam]
    tools: list[ToolParam]

    def tool_result_blocks(self) -> list[ToolResultBlockParam]:
        """The tool result blocks in the last message, in order."""
        content = self.messages[-1]["content"]
        assert not isinstance(content, str), "last message holds no tool results"
        blocks: list[ToolResultBlockParam] = []
        for block in content:
            assert isinstance(block, dict) and block["type"] == "tool_result"
            blocks.append(block)
        return blocks

    def tool_results(self) -> list[Any]:
        """The decoded tool results in the last message, in order."""
        results = []
        for block in self.tool_result_blocks():
            text = block.get("content")
            assert isinstance(text, str)
            results.append(json.loads(text))
        return results


def _message(content: list[ContentBlock], stop_reason: StopReason) -> Message:
    return Message(
        id="msg_fake",
        type="message",
        role="assistant",
        model="fake",
        content=content,
        stop_reason=stop_reason,
        stop_sequence=None,
        usage=Usage(input_tokens=0, output_tokens=0),
    )


def _tool_rounds_so_far(messages: list[MessageParam]) -> int:
    """How many tool rounds have run since the Member's latest question."""
    rounds = 0
    for message in reversed(messages):
        if message["role"] == "user" and isinstance(message["content"], str):
            break
        if message["role"] == "assistant":
            rounds += 1
    return rounds


class ScriptedClaude:
    """Makes the given rounds of tool calls, then replies with fixed text chunks.

    Every request is recorded in `requests`, so tests can see what reached Claude.
    While `paused` is set, the reply stops after its first chunk until `resume()`.
    Set `error` to make the reply raise it after its chunks, as a failing Claude API would.
    """

    def __init__(
        self,
        chunks: Sequence[str] = (),
        *,
        tool_rounds: Sequence[Sequence[ToolCall]] = (),
    ) -> None:
        self.chunks = list(chunks)
        self.tool_rounds = [list(calls) for calls in tool_rounds]
        self.requests: list[ClaudeRequest] = []
        self.paused = False
        self.error: Exception | None = None
        self._resumed = threading.Event()

    def resume(self) -> None:
        """Let a paused reply finish streaming."""
        self._resumed.set()

    async def stream(
        self, *, system: str, messages: list[MessageParam], tools: list[ToolParam]
    ) -> AsyncIterator[str | Message]:
        self.requests.append(ClaudeRequest(system, copy.deepcopy(messages), tools))
        round_index = _tool_rounds_so_far(messages)
        if round_index < len(self.tool_rounds):
            calls = self.tool_rounds[round_index]
            yield _message(
                [
                    ToolUseBlock(
                        id=f"toolu_{round_index}_{i}", type="tool_use", name=c.name, input=c.input
                    )
                    for i, c in enumerate(calls)
                ],
                "tool_use",
            )
            return
        for i, chunk in enumerate(self.chunks):
            if i == 1 and self.paused:
                # The app may run on another thread's event loop, so wait without blocking it.
                await asyncio.to_thread(self._resumed.wait, 10)
            yield chunk
        if self.error is not None:
            raise self.error
        yield _message([TextBlock(type="text", text="".join(self.chunks))], "end_turn")


PUNE = {
    "id": 1259229,
    "name": "Pune",
    "latitude": 18.51957,
    "longitude": 73.85535,
    "elevation": 560.0,
    "feature_code": "PPLA2",
    "country_code": "IN",
    "admin1_id": 1264418,
    "timezone": "Asia/Kolkata",
    "population": 3124458,
    "country_id": 1269750,
    "country": "India",
    "admin1": "Maharashtra",
}

PUNE_FORECAST = {
    "latitude": 18.5,
    "longitude": 73.875,
    "timezone": "Asia/Kolkata",
    "current_units": {"time": "iso8601", "temperature_2m": "°F", "precipitation": "inch"},
    "current": {"time": "2026-12-20T09:00", "temperature_2m": 68.4, "precipitation": 0.0},
    "hourly": {"time": ["2026-12-20T00:00"], "temperature_2m": [61.2]},
    "daily": {"time": ["2026-12-20"], "temperature_2m_max": [84.1]},
}


@dataclass
class FakeOpenMeteo:
    """Answers Open-Meteo geocoding and forecast requests from fixed data.

    Every request is recorded in `requests`, so tests can see what reached Open-Meteo.
    Set `down` to make Open-Meteo unreachable, or `status` to make it answer with an error.
    """

    places: Mapping[str, dict[str, object]] = field(default_factory=dict)
    forecast: dict[str, object] = field(default_factory=lambda: dict(PUNE_FORECAST))
    requests: list[httpx.Request] = field(default_factory=list)
    down: bool = False
    status: int = 200

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self._handle))

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.down:
            raise httpx.ConnectError("Open-Meteo is unreachable", request=request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": True, "reason": "Server error"})
        if request.url.copy_with(query=None) == GEOCODING_URL:
            place = self.places.get(request.url.params["name"])
            # Open-Meteo leaves out "results" entirely when nothing matches.
            body: dict[str, object] = {"generationtime_ms": 0.5}
            if place is not None:
                body["results"] = [place]
            return httpx.Response(200, json=body)
        if request.url.copy_with(query=None) == FORECAST_URL:
            return httpx.Response(200, json=self.forecast)
        return httpx.Response(404)

    def forecast_requests(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.copy_with(query=None) == FORECAST_URL]
