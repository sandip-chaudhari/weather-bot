"""Adapter from the Claude port to the Anthropic Messages API."""

from collections.abc import AsyncIterator

import anthropic
from anthropic.types import Message, MessageParam, ToolParam

DEFAULT_MODEL = "claude-haiku-5-5"
MAX_TOKENS = 16000


class ClaudeAPI:
    """Streams one Claude response using the Anthropic SDK: text deltas, then the whole Message."""

    def __init__(self, client: anthropic.AsyncAnthropic, model: str = DEFAULT_MODEL) -> None:
        self._client = client
        self._model = model

    async def stream(
        self, *, system: str, messages: list[MessageParam], tools: list[ToolParam]
    ) -> AsyncIterator[str | Message]:
        async with self._client.messages.stream(
            model=self._model,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=messages,
            tools=tools,
        ) as stream:
            async for text in stream.text_stream:
                yield text
            yield await stream.get_final_message()
