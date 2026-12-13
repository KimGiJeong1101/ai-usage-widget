"""한 줄 띠 화면(assets/web/strip.html)을 Playwright의 Chromium으로 띄워서, 상태별
글자·색, 클릭과 끌기 구분, 폭 맞추기, 언어 바꾸기를 확인한다. 다른 화면 테스트와
같이 가짜 window.pywebview.api를 먼저 넣고 pywebviewready를 직접 일으킨다.

Chromium이 필요하다: playwright install chromium
"""

import json
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

STRIP_PAGE = Path(__file__).parent.parent / "usage_widget" / "assets" / "web" / "strip.html"

_FAKE_API = """
window.__calls = { open: 0, drag: 0, close: 0, fit: [] };
window.pywebview = {
  api: {
    get_initial_data: async () => window.__initial,
    open_popup: () => { window.__calls.open += 1; },
    drag_ended: () => { window.__calls.drag += 1; },
    close_strip: () => { window.__calls.close += 1; },
    fit_width: (w) => { window.__calls.fit.push(w); },
  },
};
"""


def _initial(state):
    return {"state": state, "theme": "light", "glass": None, "opacity": 100}


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def open_strip(browser):
    pages = []

    def _open(state):
        page = browser.new_page(viewport={"width": 220, "height": 34})
        page.add_init_script(f"window.__initial = {json.dumps(_initial(state))};" + _FAKE_API)
        page.goto(STRIP_PAGE.as_uri())
        page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
        page.wait_for_function("window.__calls.fit.length > 0")
        pages.append(page)
        return page

    yield _open
    for page in pages:
        page.close()


def _texts(page):
    return page.locator("#strip > span, #strip > b").all_inner_texts()


def test_usage_shows_session_and_weekly_with_severity_colors(open_strip):
    page = open_strip({"state": "usage", "session": 31, "week": 93, "failed": False, "language": "ko"})

    assert _texts(page) == ["세션", "31%", "·", "주간", "93%"]
    colors = page.locator("b.v").evaluate_all("els => els.map(e => getComputedStyle(e).color)")
    # 31%는 파랑(--accent), 93%는 빨강(--red). usage.html 게이지와 같은 기준.
    assert colors == ["rgb(59, 130, 246)", "rgb(239, 68, 68)"]
    assert page.locator(".fail-dot").count() == 0


def test_failed_refresh_keeps_numbers_and_adds_red_dot(open_strip):
    page = open_strip({"state": "usage", "session": 31, "week": 40, "failed": True, "language": "ko"})

    assert "31%" in _texts(page)
    assert page.locator(".fail-dot").get_attribute("title") == "갱신 실패 · 이전 값"


@pytest.mark.parametrize(
    "state, text",
    [("logged_out", "로그인 필요"), ("connecting", "연결 중…")],
)
def test_no_usage_states_show_message_not_zero(open_strip, state, text):
    page = open_strip({"state": state, "language": "ko"})

    assert _texts(page) == [text]
    assert page.locator("b.v").count() == 0


def test_click_opens_popup_but_drag_does_not(open_strip):
    page = open_strip({"state": "usage", "session": 1, "week": 2, "language": "ko"})

    page.mouse.move(100, 17)
    page.mouse.down()
    page.mouse.up()
    page.mouse.down()
    page.mouse.move(150, 20)
    page.mouse.up()

    assert page.evaluate("window.__calls.open") == 1
    assert page.evaluate("window.__calls.drag") == 1


def test_window_width_follows_text(open_strip):
    page = open_strip({"state": "usage", "session": 1, "week": 2, "language": "ko"})
    short = page.evaluate("window.__calls.fit.at(-1)")

    page.evaluate("window.__pushStrip({state: 'usage', session: 100, week: 100, language: 'ko'})")
    longer = page.evaluate("window.__calls.fit.at(-1)")

    text_width = page.evaluate("document.getElementById('strip').getBoundingClientRect().width")
    # 왼쪽 여백 14 + 간격 4 + 닫기 22 + 오른쪽 여백 4 + 테두리 2
    assert longer == pytest.approx(text_width + 46, abs=1)
    assert longer > short


def test_pushed_language_changes_labels_and_tooltip(open_strip):
    page = open_strip({"state": "usage", "session": 1, "week": 2, "language": "ko"})

    page.evaluate("window.__pushStrip({state: 'usage', session: 1, week: 2, language: 'en'})")

    assert _texts(page)[0] == "Session"
    assert page.locator("#panel").get_attribute("title") == "Click for details · drag to move"


def test_close_button_shows_on_hover_and_only_closes(open_strip):
    page = open_strip({"state": "usage", "session": 1, "week": 2, "language": "ko"})
    opacity = "getComputedStyle(document.getElementById('btn-x')).opacity"

    page.hover("#strip")
    page.wait_for_function(f"{opacity} === '1'")
    page.click("#btn-x")

    assert page.evaluate("window.__calls.close") == 1
    # 닫기를 눌렀다고 사용량 팝업까지 열리면 안 된다.
    assert page.evaluate("window.__calls.open") == 0


def test_close_button_hidden_without_hover(open_strip):
    page = open_strip({"state": "usage", "session": 1, "week": 2, "language": "ko"})

    assert page.evaluate("getComputedStyle(document.getElementById('btn-x')).opacity") == "0"
