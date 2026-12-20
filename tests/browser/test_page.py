from typing import Any

from playwright.sync_api import Geolocation, Page, expect
from pytest_playwright import CreateContextCallback

from tests.fakes import ScriptedClaude
from weather_bot.app import REPLY_FAILED


def ask(page: Page, question: str, answer: str) -> None:
    page.get_by_label("Your question").fill(question)
    page.get_by_role("button", name="Send").click()
    expect(page.get_by_text(answer)).to_be_visible()


def test_member_asks_a_question_and_sees_the_answer(
    page: Page, app_url: str, claude: ScriptedClaude
) -> None:
    claude.chunks = ["Light rain ", "is likely ", "tomorrow."]

    page.goto(app_url)
    ask(page, "Will it rain tomorrow?", "Light rain is likely tomorrow.")

    expect(page.get_by_text("Will it rain tomorrow?")).to_be_visible()


def test_follow_up_question_sends_the_earlier_turns(
    page: Page, app_url: str, claude: ScriptedClaude
) -> None:
    page.goto(app_url)
    claude.chunks = ["No rain on Saturday."]
    ask(page, "Will it rain in Pune on Saturday?", "No rain on Saturday.")
    claude.chunks = ["Sunday looks dry too."]
    ask(page, "And Sunday?", "Sunday looks dry too.")

    assert claude.requests[-1].messages == [
        {"role": "user", "content": "Will it rain in Pune on Saturday?"},
        {"role": "assistant", "content": "No rain on Saturday."},
        {"role": "user", "content": "And Sunday?"},
    ]


def test_send_is_disabled_while_a_reply_streams(
    page: Page, app_url: str, claude: ScriptedClaude
) -> None:
    claude.chunks = ["Light rain ", "is likely tomorrow."]
    claude.paused = True
    send = page.get_by_role("button", name="Send")

    page.goto(app_url)
    page.get_by_label("Your question").fill("Will it rain tomorrow?")
    send.click()

    expect(page.get_by_text("Light rain")).to_be_visible()
    expect(send).to_be_disabled()
    claude.resume()
    expect(page.get_by_text("Light rain is likely tomorrow.")).to_be_visible()
    expect(send).to_be_enabled()


def test_refresh_starts_a_new_chat(page: Page, app_url: str, claude: ScriptedClaude) -> None:
    claude.chunks = ["No rain on Saturday."]
    page.goto(app_url)
    ask(page, "Will it rain in Pune on Saturday?", "No rain on Saturday.")

    page.reload()
    claude.chunks = ["Sunday looks dry."]
    ask(page, "And Sunday?", "Sunday looks dry.")

    assert claude.requests[-1].messages == [{"role": "user", "content": "And Sunday?"}]


PUNE_GEOLOCATION: Geolocation = {"latitude": 18.52, "longitude": 73.86}


def ask_and_capture_body(page: Page, question: str, answer: str) -> dict[str, Any]:
    """Ask a question, returning the JSON body the page posted to /chat."""
    with page.expect_request("**/chat") as request:
        ask(page, question, answer)
    body = request.value.post_data_json
    assert isinstance(body, dict)
    return body


def test_question_carries_the_browser_location_when_allowed(
    new_context: CreateContextCallback, app_url: str, claude: ScriptedClaude
) -> None:
    page = new_context(geolocation=PUNE_GEOLOCATION, permissions=["geolocation"]).new_page()
    claude.chunks = ["No rain today."]

    page.goto(app_url)
    body = ask_and_capture_body(page, "Will it rain today?", "No rain today.")

    assert body["coords"] == {"lat": 18.52, "lon": 73.86}
    assert "latitude 18.52, longitude 73.86" in claude.requests[-1].system


def test_question_carries_no_location_when_denied(
    new_context: CreateContextCallback, app_url: str, claude: ScriptedClaude
) -> None:
    # Without the geolocation permission granted, the browser denies the request.
    page = new_context(geolocation=PUNE_GEOLOCATION).new_page()
    claude.chunks = ["Which place should I check?"]

    page.goto(app_url)
    body = ask_and_capture_body(page, "Will it rain today?", "Which place should I check?")

    assert "coords" not in body
    assert "browser's location is not available" in claude.requests[-1].system


def test_failed_reply_shows_the_error_and_send_works_again(
    page: Page, app_url: str, claude: ScriptedClaude
) -> None:
    claude.error = RuntimeError("Claude API is down")
    send = page.get_by_role("button", name="Send")

    page.goto(app_url)
    page.get_by_label("Your question").fill("Will it rain tomorrow?")
    send.click()

    expect(page.get_by_text(REPLY_FAILED, exact=True)).to_be_visible()
    expect(send).to_be_enabled()

    claude.error = None
    claude.chunks = ["Light rain is likely tomorrow."]
    ask(page, "Will it rain tomorrow?", "Light rain is likely tomorrow.")
    # The failed question never joined the Chat.
    assert claude.requests[-1].messages == [{"role": "user", "content": "Will it rain tomorrow?"}]
