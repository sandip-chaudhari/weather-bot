from playwright.sync_api import Page, expect

from tests.fakes import ScriptedClaude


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
