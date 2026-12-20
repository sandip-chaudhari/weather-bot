"""The Chat: turns exchanged between Members and weather-bot, and the port to Claude."""

from collections.abc import AsyncIterator
from typing import Literal, Protocol

from pydantic import BaseModel

SYSTEM_PROMPT = (
    "You are weather-bot, a friendly assistant that answers a small group's "
    "questions about the weather. Keep answers short."
)


class Turn(BaseModel):
    """One message in a Chat, from a Member or from weather-bot."""

    role: Literal["member", "bot"]
    text: str


class Claude(Protocol):
    """Anything that can stream Claude's reply text for a Chat."""

    def stream_text(self, *, system: str, turns: list[Turn]) -> AsyncIterator[str]: ...


def reply(claude: Claude, turns: list[Turn]) -> AsyncIterator[str]:
    """Stream weather-bot's reply to the latest Member turn in a Chat."""
    return claude.stream_text(system=SYSTEM_PROMPT, turns=turns)
