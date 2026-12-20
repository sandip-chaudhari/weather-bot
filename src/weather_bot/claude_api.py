"""Adapter from the Claude port to the Anthropic Messages API."""

from collections.abc import AsyncIterator

import anthropic
from anthropic.types import MessageParam

from weather_bot.chat import Turn

DEFAULT_MODEL = "claude-haiku-5-5"
MAX_TOKENS = 16000


def _to_message(turn: Turn) -> MessageParam:
    if turn.role == "member":
        return {"role": "user", "content": turn.text}
    return {"role": "assistant", "content": turn.text}


class ClaudeAPI:
    """Streams Claude's reply text using the Anthropic SDK."""

    def __init__(self, client: anthropic.AsyncAnthropic, model: str = DEFAULT_MODEL) -> None:
        self._client = client
        self._model = model

    async def stream_text(self, *, system: str, turns: list[Turn]) -> AsyncIterator[str]:
        async with self._client.messages.stream(
            model=self._model,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=[_to_message(turn) for turn in turns],
        ) as stream:
            async for text in stream.text_stream:
                yield text
