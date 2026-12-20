"""Test doubles that stand in for Claude behind the chat endpoint."""

from collections.abc import AsyncIterator, Sequence

from weather_bot.chat import Turn


class ScriptedClaude:
    """Replies with a fixed list of text chunks and records what it was asked."""

    def __init__(self, chunks: Sequence[str]) -> None:
        self.chunks = list(chunks)
        self.calls: list[tuple[str, list[Turn]]] = []

    async def stream_text(self, *, system: str, turns: list[Turn]) -> AsyncIterator[str]:
        self.calls.append((system, turns))
        for chunk in self.chunks:
            yield chunk
