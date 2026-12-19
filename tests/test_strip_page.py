"""미니 모드 띠 화면(assets/web/strip.html)을 Playwright의 Chromium으로 띄워서, 상태별
글자·색, 클릭과 끌기 구분, 폭 맞추기, 언어 바꾸기를 확인한다. 다른 화면 테스트와
같이 가짜 window.pywebview.api를 먼저 넣고 pywebviewready를 직접 일으킨다.

Chromium이 필요하다: playwright install chromium
"""

import json
import time
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from usage_widget import webui

STRIP_PAGE = Path(__file__).parent.parent / "usage_widget" / "assets" / "web" / "strip.html"

_FAKE_API = """
window.__calls = { open: 0, close: 0, fit: [] };
window.pywebview = {
  api: {
    get_initial_data: async () => window.__initial,
    open_popup: () => { window.__calls.open += 1; },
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
        page = browser.new_page(viewport={"width": 320, "height": webui._STRIP_HEIGHT})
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
    """화면에 보이는 글자를 순서대로. 리셋 시각을 모를 때의 빈 줄(.left-none)은 뺀다."""
    return page.locator("#strip .k, #strip b.v, #strip .left, #strip .msg").all_inner_texts()


@pytest.mark.parametrize("lang", ["ko", "en", "ja", "zh-CN"])
def test_service_label_keeps_width(open_strip, lang):
    state = {"state": "usage", "session": 81, "week": 13, "language": lang}
    page = open_strip({**state, "service": "claude"})
    page.evaluate("document.fonts.ready")
    widths = []
    for service in ("claude", "codex"):
        page.evaluate("s => window.__pushStrip(s)", {**state, "service": service})
        assert page.locator(".service").all_inner_texts() == [service.capitalize()]
        widths.append(page.evaluate("window.__calls.fit.at(-1)"))
    assert widths[0] == widths[1]
    page.evaluate("window.__pushStrip({state:'logged_out',action:'login'})")
    assert page.locator(".service").count() == 0


def test_codex_label_and_values_change_together(open_strip):
    page = open_strip({"state": "usage", "service": "codex", "session": 81, "week": 13, "language": "ko"})
    assert "Codex" in page.locator("#strip").inner_text()
    assert _texts(page) == ["세션", "81%", "주간", "13%"]
    page.evaluate("window.__pushStrip({state:'usage', session:3, week:5, language:'ko'})")
    assert "Codex" not in page.locator("#strip").inner_text()
    assert _texts(page) == ["세션", "3%", "주간", "5%"]


def test_usage_shows_session_and_weekly_with_severity_colors(open_strip):
    page = open_strip({"state": "usage", "session": 31, "week": 93, "failed": False, "language": "ko"})

    assert _texts(page) == ["세션", "31%", "주간", "93%"]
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


def test_login_actions(open_strip):
    page = open_strip({"state": "logged_out", "action": "login"})
    assert _texts(page) == ["로그인하기"]
    page.evaluate("window.__pushStrip({state:'logged_out',action:'relogin'})")
    assert _texts(page) == ["다시 로그인"]
    page.evaluate("window.__pushStrip({state:'login_pending',service:'claude'})")
    assert _texts(page) == ["로그인 취소"]
    page.evaluate("window.__pushStrip({state:'retry',service:'codex'})")
    assert _texts(page) == ["조회 실패 · 다시 시도"]


def test_click_opens_popup_but_drag_does_not(open_strip):
    page = open_strip({"state": "usage", "session": 1, "week": 2, "language": "ko"})

    page.mouse.move(100, 35)
    page.mouse.down()
    page.mouse.up()
    page.mouse.down()
    page.mouse.move(150, 20)
    page.mouse.up()

    # 끌기는 창만 옮기고(pywebview easy_drag) 팝업을 열지 않는다. 자리는 저장하지 않는다.
    assert page.evaluate("window.__calls.open") == 1


def test_window_width_follows_text(open_strip):
    page = open_strip({"state": "usage", "session": 1, "week": 2, "language": "ko"})
    short = page.evaluate("window.__calls.fit.at(-1)")

    # 칸은 최소 104px라 숫자만 커져서는 안 늘어난다. 이름이 긴 일본어("セッション")로 늘린다.
    page.evaluate("window.__pushStrip({state: 'usage', session: 100, week: 100, language: 'ja'})")
    longer = page.evaluate("window.__calls.fit.at(-1)")

    text_width = page.evaluate("document.getElementById('strip').getBoundingClientRect().width")
    # 왼쪽 여백 16 + 간격 4 + 닫기 22 + 오른쪽 여백 4 + 테두리 2
    assert longer == pytest.approx(text_width + 48, abs=1)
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


def _in_minutes(minutes):
    return int((time.time() + minutes * 60) * 1000)


def test_session_reset_time_shows_under_session_gauge(open_strip):
    page = open_strip({"state": "usage", "session": 39, "week": 34, "language": "ko",
                       "session_resets_at": _in_minutes(130.5)})

    assert _texts(page) == ["세션", "39%", "2시간 11분 후", "주간", "34%"]
    assert page.locator(".left").get_attribute("title") == "세션 리셋까지 남은 시간"


def test_weekly_reset_time_shows_days(open_strip):
    page = open_strip({"state": "usage", "session": 39, "week": 34, "language": "ko",
                       "session_resets_at": _in_minutes(30), "week_resets_at": _in_minutes(6 * 1440 + 14 * 60 + 30)})

    assert _texts(page) == ["세션", "39%", "30분 후", "주간", "34%", "6일 14시간 후"]
    assert page.locator(".left").nth(1).get_attribute("title") == "주간 리셋까지 남은 시간"


@pytest.mark.parametrize("resets_at", [None, -5])
def test_no_reset_time_before_session_starts_or_after_it_passed(open_strip, resets_at):
    """리셋 시각이 없거나(아직 사용 전) 이미 지났으면 남은 시간을 아예 안 보인다."""
    page = open_strip({"state": "usage", "session": 0, "week": 34, "language": "ko",
                       "session_resets_at": None if resets_at is None else _in_minutes(resets_at)})

    assert page.locator(".left").count() == 0
    # 글자는 없어도 줄 자리는 남아서 두 칸 높이가 같다.
    heights = page.locator(".it").evaluate_all("els => els.map(e => e.getBoundingClientRect().height)")
    assert heights[0] == heights[1]


def test_gauges_follow_percent_and_color(open_strip):
    page = open_strip({"state": "usage", "session": 92, "week": 30, "language": "ko"})

    fills = page.locator(".gauge > i").evaluate_all(
        "els => els.map(e => [e.style.width, getComputedStyle(e).backgroundColor])"
    )
    assert fills == [["92%", "rgb(239, 68, 68)"], ["30%", "rgb(59, 130, 246)"]]


def test_each_item_stacks_name_number_gauge_and_time(open_strip):
    """칸마다 윗줄에 이름(왼쪽)과 숫자(오른쪽), 그 아래 막대, 맨 아래 남은 시간 순서다."""
    page = open_strip({"state": "usage", "session": 39, "week": 34, "language": "ko",
                       "session_resets_at": _in_minutes(60), "week_resets_at": _in_minutes(3000)})

    items = page.locator(".it").evaluate_all("""els => els.map(it => {
        const r = (sel) => it.querySelector(sel).getBoundingClientRect();
        return { k: r('.k'), v: r('b.v'), gauge: r('.gauge'), left: r('.left') };
    })""")
    assert len(items) == 2
    for item in items:
        assert item["k"]["right"] < item["v"]["left"]
        assert item["gauge"]["top"] >= max(item["k"]["bottom"], item["v"]["bottom"])
        assert item["left"]["top"] >= item["gauge"]["bottom"]


@pytest.mark.parametrize("language", ["ko", "en", "ja", "zh-CN"])
def test_content_fits_inside_fixed_window_height(open_strip, language):
    """창 높이(webui._STRIP_HEIGHT)는 고정이라, 가장 긴 경우(100%, 며칠 남음)에도
    내용이 위아래로 잘리면 안 된다."""
    page = open_strip({"state": "usage", "session": 100, "week": 100, "language": language,
                       "session_resets_at": _in_minutes(299), "week_resets_at": _in_minutes(6 * 1440 + 23 * 60)})

    box = page.evaluate("(() => { const b = document.getElementById('strip').getBoundingClientRect(); return [b.top, b.bottom]; })()")
    assert box[0] >= 4 and box[1] <= webui._STRIP_HEIGHT - 4


def test_reset_time_counts_down_without_new_usage(browser):
    """사용량 갱신이 없어도 30초마다 다시 그려서 남은 시간이 줄어든다."""
    page = browser.new_page(viewport={"width": 320, "height": webui._STRIP_HEIGHT})
    start = 1_800_000_000_000
    page.clock.install(time=start / 1000)
    state = {"state": "usage", "session": 39, "week": 34, "language": "ko", "session_resets_at": start + 61 * 60000}
    page.add_init_script(f"window.__initial = {json.dumps(_initial(state))};" + _FAKE_API)
    page.goto(STRIP_PAGE.as_uri())
    page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
    page.wait_for_function("document.querySelector('.left')")
    try:
        assert page.inner_text(".left") == "1시간 1분 후"
        page.clock.run_for(2 * 60 * 1000)
        assert page.inner_text(".left") == "59분 후"
    finally:
        page.close()
