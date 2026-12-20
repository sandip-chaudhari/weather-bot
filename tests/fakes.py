"""Test doubles that stand in for Claude behind the chat endpoint."""

from collections.abc import AsyncIterator, Sequence

from weather_bot.chat import Turn


class ScriptedClaude:
    """Replies with a fixed list of text chunks."""

    def __init__(self, chunks: Sequence[str]) -> None:
        self.chunks = list(chunks)

    async def stream_text(self, *, system: str, turns: list[Turn]) -> AsyncIterator[str]:
        for chunk in self.chunks:
            yield chunk
