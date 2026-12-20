import json
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import anthropic
import httpx2
import pytest

from fastapi.testclient import TestClient

from tests.fakes import PUNE, PUNE_FORECAST, FakeOpenMeteo, ScriptedClaude, ToolCall
from weather_bot.app import create_app
from weather_bot.weather import OpenMeteo


def read_events(body: str) -> list[tuple[str, object]]:
    """Parse an SSE body into (event, data) pairs."""
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((fields["event"], json.loads(fields["data"])))
    return events


SUNDAY_MORNING_IN_PUNE = datetime(2026, 12, 20, 9, 30, tzinfo=ZoneInfo("Asia/Kolkata"))


def make_client(
    claude: ScriptedClaude,
    open_meteo: FakeOpenMeteo | None = None,
    now: datetime = SUNDAY_MORNING_IN_PUNE,
) -> TestClient:
    open_meteo = open_meteo or FakeOpenMeteo()
    return TestClient(
        create_app(claude=claude, weather=OpenMeteo(open_meteo.client()), now=lambda: now)
    )


def ask(
    client: TestClient, question: str, coords: dict[str, float] | None = None
) -> list[tuple[str, object]]:
    body: dict[str, object] = {"turns": [{"role": "member", "text": question}]}
    if coords is not None:
        body["coords"] = coords
    response = client.post("/chat", json=body)
    assert response.status_code == 200
    return read_events(response.text)


def test_member_question_streams_back_as_text_deltas_then_done() -> None:
    claude = ScriptedClaude(["Light rain ", "is likely ", "tomorrow."])
    client = make_client(claude)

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

    events = ask(make_client(claude), "Will it rain today?", {"lat": 18.52, "lon": 73.86})

    assert events == [
        ("delta", {"text": "Sunny all day."}),
        ("done", {}),
    ]


def test_browser_coordinates_reach_claudes_context() -> None:
    claude = ScriptedClaude(["Sunny all day."])

    ask(make_client(claude), "Will it rain today?", {"lat": 18.52, "lon": 73.86})

    system = claude.requests[0].system
    assert "latitude 18.52, longitude 73.86" in system
    assert "not available" not in system


def test_system_prompt_says_when_browser_coordinates_are_not_available() -> None:
    claude = ScriptedClaude(["Which place should I check?"])

    ask(make_client(claude), "Will it rain today?")

    system = claude.requests[0].system
    assert "browser's location is not available" in system


def test_place_found_by_find_a_place_goes_back_to_claude() -> None:
    claude = ScriptedClaude(
        ["It's warm in Pune."], tool_rounds=[[ToolCall("find_place", {"name": "Pune"})]]
    )
    client = make_client(claude, FakeOpenMeteo(places={"Pune": PUNE}))

    ask(client, "How warm is it in Pune?")

    assert claude.requests[1].tool_results() == [
        {
            "found": True,
            "name": "Pune",
            "region": "Maharashtra",
            "country": "India",
            "latitude": 18.51957,
            "longitude": 73.85535,
            "time_zone": "Asia/Kolkata",
        }
    ]


def test_place_with_no_geocoding_match_is_reported_to_claude() -> None:
    claude = ScriptedClaude(
        ["I couldn't find Atlantis."], tool_rounds=[[ToolCall("find_place", {"name": "Atlantis"})]]
    )
    client = make_client(claude, FakeOpenMeteo(places={}))

    events = ask(client, "Weather in Atlantis?")

    assert claude.requests[1].tool_results() == [{"found": False, "name": "Atlantis"}]
    assert events == [("delta", {"text": "I couldn't find Atlantis."}), ("done", {})]


def ask_for_pune_forecast(
    units: str,
) -> tuple[ScriptedClaude, FakeOpenMeteo, list[tuple[str, object]]]:
    claude = ScriptedClaude(
        ["Dry and warm."],
        tool_rounds=[
            [ToolCall("get_forecast", {"latitude": 18.52, "longitude": 73.86, "units": units})]
        ],
    )
    open_meteo = FakeOpenMeteo()
    events = ask(make_client(claude, open_meteo), "Will it rain in Pune tomorrow?")
    return claude, open_meteo, events


@pytest.mark.parametrize(
    ("units", "temperature", "wind", "precipitation"),
    [("imperial", "fahrenheit", "mph", "inch"), ("metric", "celsius", "kmh", "mm")],
)
def test_unit_system_claude_chooses_reaches_the_open_meteo_request(
    units: str, temperature: str, wind: str, precipitation: str
) -> None:
    _, open_meteo, _ = ask_for_pune_forecast(units)

    [request] = open_meteo.forecast_requests()
    assert request.url.params["latitude"] == "18.52"
    assert request.url.params["longitude"] == "73.86"
    assert request.url.params["temperature_unit"] == temperature
    assert request.url.params["wind_speed_unit"] == wind
    assert request.url.params["precipitation_unit"] == precipitation


def test_forecast_covers_the_forecast_window_with_the_weather_a_member_asks_about() -> None:
    _, open_meteo, _ = ask_for_pune_forecast("imperial")

    [request] = open_meteo.forecast_requests()
    assert request.url.params["forecast_days"] == "16"
    for section in ("current", "hourly"):
        fields = request.url.params[section].split(",")
        assert {"temperature_2m", "precipitation", "wind_speed_10m"} <= set(fields)
    assert "precipitation_probability" in request.url.params["hourly"].split(",")
    daily = request.url.params["daily"].split(",")
    assert {
        "temperature_2m_max",
        "temperature_2m_min",
        "precipitation_sum",
        "precipitation_probability_max",
        "wind_speed_10m_max",
    } <= set(daily)


def test_forecast_goes_back_to_claude_and_only_the_answer_is_streamed() -> None:
    claude, _, events = ask_for_pune_forecast("imperial")

    [forecast] = claude.requests[1].tool_results()
    assert forecast == PUNE_FORECAST
    assert events == [("delta", {"text": "Dry and warm."}), ("done", {})]


def test_system_prompt_gives_claude_today_and_the_forecast_window() -> None:
    claude = ScriptedClaude(["Sunny."])

    ask(make_client(claude, now=SUNDAY_MORNING_IN_PUNE), "Will it rain today?")

    system = claude.requests[0].system
    assert "Sunday 20 December 2026" in system
    assert "09:30" in system
    assert "Asia/Kolkata" in system
    # Open-Meteo's 16 forecast days run from today through 4 January.
    assert "16 days" in system
    assert "Monday 4 January 2027" in system


def test_earlier_turns_in_the_chat_reach_claude_in_order() -> None:
    claude = ScriptedClaude(["Sunday looks dry too."])
    client = make_client(claude)

    response = client.post(
        "/chat",
        json={
            "turns": [
                {"role": "member", "text": "Will it rain in Pune on Saturday?"},
                {"role": "bot", "text": "No rain in Pune, Maharashtra, India on Saturday."},
                {"role": "member", "text": "And Sunday?"},
            ]
        },
    )

    assert response.status_code == 200
    assert claude.requests[0].messages == [
        {"role": "user", "content": "Will it rain in Pune on Saturday?"},
        {"role": "assistant", "content": "No rain in Pune, Maharashtra, India on Saturday."},
        {"role": "user", "content": "And Sunday?"},
    ]


FIND_PUNE = ToolCall("find_place", {"name": "Pune"})
GET_PUNE_FORECAST = ToolCall(
    "get_forecast", {"latitude": 18.52, "longitude": 73.86, "units": "imperial"}
)


@pytest.mark.parametrize("call", [FIND_PUNE, GET_PUNE_FORECAST], ids=["find_place", "get_forecast"])
@pytest.mark.parametrize(
    "failure", [{"down": True}, {"status": 503}], ids=["unreachable", "error-status"]
)
def test_open_meteo_failure_reaches_claude_as_an_error_tool_result(
    call: ToolCall, failure: dict[str, Any]
) -> None:
    claude = ScriptedClaude(["I couldn't get the weather."], tool_rounds=[[call]])
    open_meteo = FakeOpenMeteo(places={"Pune": PUNE}, **failure)

    events = ask(make_client(claude, open_meteo), "Will it rain in Pune?")

    [block] = claude.requests[1].tool_result_blocks()
    assert block.get("is_error") is True
    [result] = claude.requests[1].tool_results()
    assert "couldn't get the weather" in result["error"]
    assert events == [("delta", {"text": "I couldn't get the weather."}), ("done", {})]


def claude_api_down() -> anthropic.APIConnectionError:
    return anthropic.APIConnectionError(
        request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    )


def test_claude_failure_ends_the_stream_with_an_error_event() -> None:
    claude = ScriptedClaude()
    claude.error = claude_api_down()

    events = ask(make_client(claude), "Will it rain tomorrow?")

    [(name, data)] = events
    assert name == "error"
    assert isinstance(data, dict) and "try again" in data["message"]


def test_claude_failure_mid_answer_ends_the_stream_with_an_error_event() -> None:
    claude = ScriptedClaude(["Light rain "])
    claude.error = claude_api_down()

    events = ask(make_client(claude), "Will it rain tomorrow?")

    assert [name for name, _ in events] == ["delta", "error"]


def test_page_background_image_is_served() -> None:
    client = make_client(ScriptedClaude())

    page = client.get("/")
    image = client.get("/static/sky.svg")

    assert "/static/sky.svg" in page.text
    assert image.status_code == 200
    assert image.headers["content-type"].startswith("image/svg+xml")
