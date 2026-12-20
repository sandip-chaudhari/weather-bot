from playwright.sync_api import Page, expect

from tests.fakes import ScriptedClaude


def test_member_asks_a_question_and_sees_the_answer(
    page: Page, app_url: str, claude: ScriptedClaude
) -> None:
    claude.chunks = ["Light rain ", "is likely ", "tomorrow."]

    page.goto(app_url)
    page.get_by_label("Your question").fill("Will it rain tomorrow?")
    page.get_by_role("button", name="Send").click()

    expect(page.get_by_text("Will it rain tomorrow?")).to_be_visible()
    expect(page.get_by_text("Light rain is likely tomorrow.")).to_be_visible()
