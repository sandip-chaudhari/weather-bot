import json

from fastapi.testclient import TestClient

from weather_bot.app import create_app
from tests.fakes import ScriptedClaude


def read_events(body: str) -> list[tuple[str, object]]:
    """Parse an SSE body into (event, data) pairs."""
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((fields["event"], json.loads(fields["data"])))
    return events


def test_member_question_streams_back_as_text_deltas_then_done() -> None:
    claude = ScriptedClaude(["Light rain ", "is likely ", "tomorrow."])
    client = TestClient(create_app(claude=claude))

    response = client.post(
        "/chat",
        json={"turns": [{"role": "member", "text": "Will it rain tomorrow?"}]},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert read_events(response.text) == [
        ("delta", {"text": "Light rain "}),
        ("delta", {"text": "is likely "}),
        ("delta", {"text": "tomorrow."}),
        ("done", {}),
    ]


def test_chat_accepts_browser_coordinates_with_a_question() -> None:
    claude = ScriptedClaude(["Sunny all day."])
    client = TestClient(create_app(claude=claude))

    response = client.post(
        "/chat",
        json={
            "turns": [{"role": "member", "text": "Will it rain today?"}],
            "coords": {"lat": 18.52, "lon": 73.86},
        },
    )

    assert response.status_code == 200
    assert read_events(response.text) == [
        ("delta", {"text": "Sunny all day."}),
        ("done", {}),
    ]
