"""사용량 팝업(assets/web/usage.html)을 실제 브라우저(Playwright의 Chromium)로
띄워서 화면 동작을 확인한다. test_settings_page.py와 같은 방식으로, Python 쪽
js_api 대신 가짜 window.pywebview.api를 페이지보다 먼저 넣고 pywebviewready를
직접 일으킨다.

특히 기록이 부족하거나 실패했을 때 가짜 값(0%, 엉뚱한 예측)을 보여 주지 않는지,
갱신 실패와 "기록 없음"을 구분해 보여 주는지를 본다.

Chromium이 필요하다: playwright install chromium
"""

import json
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

USAGE_PAGE = Path(__file__).parent.parent / "usage_widget" / "assets" / "web" / "usage.html"

LIMITS = [
    {"kind": "session", "label": "세션 (5시간)", "percent": 64, "reset_at": None},
    {"kind": "weekly_all", "label": "주간 (전체)", "percent": 82, "reset_at": None},
    {"kind": "weekly_scoped", "label": "주간 (Fable)", "percent": 45, "reset_at": None},
]


def _daily(values):
    today = date(2026, 12, 10)
    return [{"date": (today - timedelta(days=6 - i)).isoformat(), "value": v} for i, v in enumerate(values)]


def _initial(history, glass=None, refresh_failed=False):
    return {
        "limits": LIMITS,
        "fetched_at": 0,  # 페이지 안에서 Date.now()로 덮어쓴다
        "history": history,
        "glass": glass,
        "opacity": 70,
        "language": "ko",
        "theme": "light",
        "refresh_failed": refresh_failed,
    }


_FAKE_API = """
window.__refreshResult = null;
window.__resizeCalls = [];
window.__closeCalls = 0;
window.__switchCalls = 0;
window.__refreshCalls = 0;
window.__logoutCalls = 0;
window.__stripVisible = true;
window.pywebview = {
  api: {
    get_initial_data: async () => ({ ...window.__initial, fetched_at: Date.now() - 60000 }),
    refresh: async () => { window.__refreshCalls += 1; return window.__refreshResult; },
    resize_height_by: (dh) => window.__resizeCalls.push(dh),
    resize_by: () => {},
    close: () => { window.__closeCalls += 1; },
    switch_account: () => { window.__switchCalls += 1; },
    connect_service: (service, change) => { window.__connection = [service, change]; },
    logout: () => { window.__logoutCalls += 1; },
    open_releases: () => { window.__releasesCalls = (window.__releasesCalls || 0) + 1; },
    toggle_strip: async () => { window.__stripVisible = !window.__stripVisible; return window.__stripVisible; },
  },
};
"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def open_page(browser):
    pages = []

    def _open(initial, ready="document.querySelectorAll('.ring').length > 0"):
        page = browser.new_page(viewport={"width": 360, "height": 410})
        page.add_init_script(f"window.__initial = {json.dumps(initial)};" + _FAKE_API)
        page.goto(USAGE_PAGE.as_uri())
        page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
        page.wait_for_function(ready)
        pages.append(page)
        return page

    yield _open
    for page in pages:
        page.close()


def _outlook(state, **extra):
    base = {"state": state, "percent": None, "projected": None, "reach_at": None, "resets_at": None, "blocked_minutes": None}
    base.update(extra)
    return base


WAITING = {"session": _outlook("wait"), "weekly": _outlook("wait")}
NO_HISTORY = {"history_failed": False, "outlook": WAITING, "sessions_left": None, "daily": _daily([None] * 7)}


def test_session_and_weekly_are_rings_others_are_rows(open_page):
    page = open_page(_initial(NO_HISTORY))
    assert page.locator(".ring-name").all_inner_texts() == ["세션 (5시간)", "주간 (전체)"]
    assert page.locator(".ring-num").all_inner_texts() == ["64%", "82%"]
    assert page.locator(".row-label").all_inner_texts() == ["주간 (Fable)"]


def test_no_history_shows_collecting_note_not_zero_bars(open_page):
    page = open_page(_initial(NO_HISTORY))
    # 예측 칸은 숨기지 않고 "재는 중" 문구로 보인다. 숫자를 지어내지 않는다.
    assert page.locator("#forecast").is_visible()
    assert "속도를 재는 중" in page.locator("#fc-session .fc-main").inner_text()
    assert "wait" in page.locator("#fc-weekly").get_attribute("class")
    assert "5시간 세션을 3번쯤 쓰고 나면" in page.locator("#fc-count").inner_text()
    assert "calm" in page.locator("#fc-tag").get_attribute("class"), "도달 예상이 없는데 예상 글자가 주황이다"
    assert page.locator("#daily .bar.none").count() == 7, "기록 없는 날이 점선 칸이 아니다"
    note = page.locator("#chart-note")
    assert note.is_visible() and "모으는 중" in note.inner_text()


def test_forecast_lines_and_daily_bars(open_page):
    history = {
        "history_failed": False,
        "outlook": {
            "session": _outlook("reach", percent=64, reach_at=0, resets_at=0, blocked_minutes=30),
            "weekly": _outlook("safe", percent=40, projected=61, resets_at=0),
        },
        "sessions_left": 3.64,
        "daily": _daily([12, None, 6, 52, 64, 58, 47]),
    }
    page = open_page(_initial(history))
    assert page.locator("#forecast").is_visible()
    assert "한도 도달" in page.locator("#fc-session .fc-main").inner_text()
    assert "약 30분 동안 못 씀" in page.locator("#fc-session .fc-sub").inner_text()
    assert "warn" in page.locator("#fc-session").get_attribute("class")
    assert page.locator("#fc-weekly .fc-main").inner_text() == "이대로면 리셋 직전 약 61% 사용 · 여유"
    assert "ok" in page.locator("#fc-weekly").get_attribute("class")
    assert "calm" not in page.locator("#fc-tag").get_attribute("class")
    # 3.64번 -> "약 3.6번", 막대는 꽉 찬 3칸 + 일부 찬 1칸
    assert "약 3.6번 더" in page.locator("#fc-count").inner_text()
    assert page.locator("#fc-pips i").count() == 4
    assert page.locator("#daily .bar.none").count() == 1
    assert page.locator("#daily .bar.today").count() == 1
    assert page.locator(".day-label").last.inner_text() == "오늘"
    assert not page.locator("#chart-note").is_visible()


@pytest.mark.parametrize("projected, text, tone", [(79, "이대로면 리셋 직전 약 79% 사용 · 여유", "ok"), (80, "이대로면 리셋 직전 약 80% 사용 · 주의", "tight")])
def test_safe_forecast_says_tight_from_80_percent(open_page, projected, text, tone):
    # 리셋 전엔 한도에 안 닿아도 93%처럼 남는 게 적을 때 "여유"라고 하면 숫자와 말이 어긋난다.
    # 한도 알림 기준(80%)부터 "주의"와 노란 점으로 알린다.
    history = {
        "history_failed": False,
        "outlook": {"session": _outlook("safe", percent=50, projected=projected, resets_at=0), "weekly": _outlook("wait")},
        "sessions_left": None,
        "daily": _daily([None] * 7),
    }
    page = open_page(_initial(history))
    line = page.locator("#fc-session")
    assert line.locator(".fc-main").inner_text() == text
    assert line.get_attribute("class").split() == ["fc-line", tone]
    dot = line.locator(".fc-key").evaluate("el => getComputedStyle(el, '::before').backgroundColor")
    expected = page.evaluate(
        """name => { const probe = document.createElement('div'); probe.style.background = `var(--${name})`;
        document.body.append(probe); const c = getComputedStyle(probe).backgroundColor; probe.remove(); return c; }""",
        "yellow" if tone == "tight" else "green",
    )
    assert dot == expected
    # 빠듯해도 한도 도달 예상은 아니므로 "예상" 꼬리표를 주황으로 바꾸지 않는다.
    assert "calm" in page.locator("#fc-tag").get_attribute("class")


def test_daily_column_tooltip_and_hover(open_page):
    # 거의 안 쓴 날은 막대가 2px뿐이라, 설명(title)과 색 변화가 그날 칸 전체에 걸려 있어야 한다.
    history = {**NO_HISTORY, "daily": _daily([1, None, 6, 52, 64, 58, 47])}
    page = open_page(_initial(history))
    cols = page.locator("#daily .day-col")
    assert [cols.nth(i).get_attribute("title") for i in (0, 1, 6)] == ["금 · 1%p", "토 · 기록 없음", "오늘 · 47%p"]
    bg = "el => getComputedStyle(el).backgroundColor"
    first_bar = cols.nth(0).locator(".bar")
    before = first_bar.evaluate(bg)
    # 막대가 아니라 칸 맨 위 빈 곳에 마우스를 올린다.
    cols.nth(0).hover(position={"x": 5, "y": 2})
    page.wait_for_timeout(300)  # 색 바뀌는 효과(0.15초)가 끝날 때까지
    after = first_bar.evaluate(bg)
    assert after != before, "칸에 마우스를 올렸는데 막대 색이 그대로다"
    assert after == cols.nth(6).locator(".bar").evaluate(bg), "올린 칸의 막대가 오늘 막대처럼 진해지지 않았다"


def _ms(dt):
    # 시간대 정보 없는 로컬 시각. 테스트 PC와 브라우저가 같은 시간대를 쓴다.
    return int(dt.timestamp() * 1000)


@pytest.mark.parametrize(
    "reach, expected_when",
    [
        (datetime(2026, 12, 14, 15, 30), "오후 3:30"),       # 오늘: 시각만
        (datetime(2026, 12, 15, 14, 8), "내일 오후 2:08"),   # 내일: 요일 대신 "내일"
        (datetime(2026, 12, 17, 9, 0), "목(12/17) 오전 9:00"),  # 모레 이후: 요일과 날짜
    ],
)
def test_forecast_time_says_tomorrow_or_weekday_with_date(browser, reach, expected_when):
    """2026-12-14 월요일에 "화 오후 2:08"을 다음 주 화요일로 읽는 일이 있었다."""
    history = {
        "history_failed": False,
        "outlook": {
            "session": _outlook("wait"),
            "weekly": _outlook("reach", percent=40, reach_at=_ms(reach),
                               resets_at=_ms(datetime(2026, 12, 21, 0, 59)), blocked_minutes=600),
        },
        "sessions_left": None,
        "daily": _daily([None] * 7),
    }
    page = browser.new_page(viewport={"width": 360, "height": 410})
    page.clock.install(time=datetime(2026, 12, 14, 10, 4).timestamp())
    page.add_init_script(f"window.__initial = {json.dumps(_initial(history))};" + _FAKE_API)
    try:
        page.goto(USAGE_PAGE.as_uri())
        page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
        page.wait_for_function("document.querySelectorAll('.ring').length > 0")
        assert page.locator("#fc-weekly .fc-main").inner_text() == f"이 속도면 {expected_when}쯤 한도 도달"
        assert page.locator("#fc-weekly .fc-sub").inner_text().startswith("리셋은 월(12/21) 오전 12:59")
    finally:
        page.close()


def test_forecast_full_and_idle_states(open_page):
    # 리셋까지 남은 시간은 화면이 지금 시각 기준으로 계산한다: 72분 뒤 리셋 -> "1시간 12분 남음"
    resets_at = int(time.time() * 1000) + 72 * 60000
    history = {
        "history_failed": False,
        "outlook": {"session": _outlook("full", percent=100, resets_at=resets_at),
                    "weekly": _outlook("full", percent=100)},
        "sessions_left": 2.0,
        "daily": _daily([None] * 7),
    }
    page = open_page(_initial(history))
    assert "한도를 다 썼어요" in page.locator("#fc-session .fc-main").inner_text()
    assert "1시간 12분 남음" in page.locator("#fc-session .fc-sub").inner_text()
    assert not page.locator("#fc-count").is_visible(), "주간을 다 썼는데 남은 세션 수를 보인다"

    idle = {**history, "outlook": {"session": _outlook("idle", percent=64), "weekly": _outlook("full", percent=100)}}
    page = open_page(_initial(idle))
    assert "최근에 안 씀 · 64% 그대로" in page.locator("#fc-session .fc-main").inner_text()
    assert "ok" in page.locator("#fc-session").get_attribute("class")


def test_history_failure_is_shown_differently_from_empty(open_page):
    page = open_page(_initial({"history_failed": True, "outlook": None, "sessions_left": None, "daily": []}))
    note = page.locator("#chart-note")
    assert note.is_visible()
    assert "저장하지 못했어요" in note.inner_text()
    assert "failed" in note.get_attribute("class")
    assert not page.locator("#forecast").is_visible(), "기록을 못 읽었는데 예측 칸이 보인다"


def test_refresh_failure_shows_retry_and_recovers(open_page):
    page = open_page(_initial(NO_HISTORY))
    assert "1분 전 갱신" in page.locator("#foot-text").inner_text()
    assert page.locator("#btn-refresh").is_visible()

    page.click("#btn-refresh")  # 가짜 refresh()가 null -> 실패
    page.wait_for_function("document.getElementById('foot').classList.contains('failed')")
    assert "갱신 실패" in page.locator("#foot-text").inner_text()
    assert page.locator("#btn-retry").is_visible()
    assert not page.locator("#btn-refresh").is_visible()

    page.evaluate(f"window.__refreshResult = {{ limits: {json.dumps(LIMITS)}, fetched_at: Date.now() }}")
    page.click("#btn-retry")
    page.wait_for_function("!document.getElementById('foot').classList.contains('failed')")
    assert "방금 전 갱신" in page.locator("#foot-text").inner_text()
    # 수동 새로고침 결과에는 기록이 없으므로, 그 전에 받은 막대가 지워지면 안 된다.
    assert page.locator("#daily .bar.none").count() == 7


def test_opened_after_failed_refresh_shows_failure(open_page):
    page = open_page(_initial(NO_HISTORY, refresh_failed=True))
    assert page.locator("#btn-retry").is_visible()


def test_close_button_only_when_pinned(open_page):
    page = open_page(_initial(NO_HISTORY))
    assert not page.locator("#btn-close").is_visible()
    page.click("#btn-pin")
    assert page.locator("#btn-close").is_visible()
    # 고정하면 파란색(--accent). 공통 버튼 색 규칙에 덮이지 않는지 실제 색으로 본다.
    page.mouse.move(0, 300)
    assert page.locator("#btn-pin").evaluate("e => getComputedStyle(e).color") == "rgb(59, 130, 246)"
    page.click("#btn-close")
    assert page.evaluate("window.__closeCalls") == 1


def test_glass_uses_opacity_as_background_strength(open_page):
    page = open_page(_initial(NO_HISTORY, glass="square"))
    classes = page.evaluate("document.documentElement.className")
    assert "glass" in classes and "glass-square" in classes
    alpha = float(page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--panel-alpha')"))
    assert 0.35 < alpha < 0.9, "투명도 70%가 바탕 진하기로 바뀌지 않았다"


def test_no_glass_keeps_solid_background(open_page):
    page = open_page(_initial(NO_HISTORY))
    assert "glass" not in page.evaluate("document.documentElement.className")
    alpha = page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--panel-alpha')").strip()
    assert alpha == "1"


def test_window_is_fitted_to_content(open_page):
    page = open_page(_initial(NO_HISTORY))
    page.wait_for_function("window.__resizeCalls.length > 0")
    page.wait_for_timeout(300)
    # 창 크기 변경은 늦게 반영되므로, 처음 열 때 두 번 요청하면 같은 차이가 두 번 더해진다.
    assert page.evaluate("window.__resizeCalls.length") == 1, "처음 열 때 높이 맞춤을 여러 번 요청했다"
    delta = page.evaluate("window.__resizeCalls[0]")
    page.set_viewport_size({"width": 360, "height": 410 + int(delta)})
    content = page.evaluate("[document.getElementById('content').scrollHeight, document.getElementById('content').clientHeight]")
    assert content[0] <= content[1] + 1, "맞춘 높이에서도 내용이 넘친다"


ACCOUNT = {"email": "someone.with.a.very.long.address@example-company.com", "name": "홍길동", "organization": "Example Org"}
_OUT_READY = "!document.getElementById('scr-out').hidden"


def test_account_line_and_menu(open_page):
    page = open_page({**_initial(NO_HISTORY), "account": ACCOUNT})
    who = page.locator("#who")
    assert who.is_visible()
    assert page.locator("#who-text").inner_text() == ACCOUNT["email"]
    # 긴 이메일은 줄을 넘기지 않고 말줄임으로 자른다.
    assert page.eval_on_selector("#who-text", "el => el.scrollWidth > el.clientWidth")
    assert not page.locator("#acct-menu").is_visible()
    who.click()
    assert page.locator("#acct-menu").is_visible()
    assert page.locator("#acct-name").inner_text() == "홍길동"
    assert page.locator("#acct-email").inner_text() == ACCOUNT["email"]
    assert page.locator("#acct-org").inner_text() == "조직: Example Org"


@pytest.mark.parametrize("service", ["claude", "codex"])
def test_account_service_is_not_a_user_name(open_page, service):
    account = ACCOUNT if service == "claude" else {"email": ACCOUNT["email"]}
    page = open_page({**_initial(NO_HISTORY), "service": service, "account": account, "preview": True, "multi_service": True})
    page.click("#who")
    assert page.locator("#acct-service").inner_text() == service.capitalize()
    assert page.locator("#acct-email").inner_text() == ACCOUNT["email"]
    assert page.locator("#acct-name").is_visible() == (service == "claude")
    assert page.locator("#acct-org").is_visible() == (service == "claude")


def test_click_outside_menu_closes_only_menu(open_page):
    page = open_page({**_initial(NO_HISTORY), "account": ACCOUNT})
    page.click("#who")
    page.click("#btn-refresh")
    assert not page.locator("#acct-menu").is_visible()
    # 메뉴를 닫는 클릭이 새로고침까지 누르면 안 된다.
    assert page.evaluate("window.__refreshCalls") == 0
    assert page.evaluate("window.__closeCalls") == 0


@pytest.mark.parametrize("service,target", [("claude", "codex"), ("codex", "claude")])
@pytest.mark.parametrize("change", [True, False])
def test_dev_service_and_account_are_separate(open_page, service, target, change):
    page = open_page({**_initial(NO_HISTORY), "account": ACCOUNT, "dev": True, "multi_service": True, "service": service})
    page.click("#who")
    assert page.locator("#btn-service").inner_text() == target.capitalize() + "로 전환"
    page.click("#btn-switch" if change else "#btn-service")
    assert page.evaluate("window.__connection") == [service if change else target, change]
    assert page.evaluate("[window.__logoutCalls,window.__closeCalls]") == [0, 1]


def test_switch_account_from_menu(open_page):
    page = open_page({**_initial(NO_HISTORY), "account": ACCOUNT})
    page.click("#who")
    assert not page.locator("#btn-service").is_visible()
    page.click("#btn-switch")
    assert page.locator("#btn-login").is_visible()
    assert page.evaluate("[window.__switchCalls, window.__logoutCalls]") == [0, 0]
    page.evaluate(f"window.__pushUsage({json.dumps({'limits': LIMITS, 'history': NO_HISTORY})})")
    assert page.locator("#scr-out").is_visible()
    page.click("#btn-login")
    assert page.evaluate("[window.__switchCalls, window.__closeCalls]") == [1, 1]


def test_logout_from_menu_shows_login_screen(open_page):
    page = open_page({**_initial(NO_HISTORY), "account": ACCOUNT})
    page.click("#who")
    page.click("#btn-logout")
    assert page.evaluate("window.__logoutCalls") == 1
    page.evaluate(f"window.__pushUsage({json.dumps({'limits': LIMITS, 'history': NO_HISTORY})})")
    assert page.locator("#scr-out").is_visible()
    assert page.locator("#out-title").inner_text() == "서비스를 선택하세요"
    assert page.locator("#btn-login").is_visible()
    assert page.evaluate("window.__closeCalls") == 0


def test_dev_logout_returns_to_strip_or_remaining_service(open_page):
    page = open_page({**_initial(NO_HISTORY), "account": ACCOUNT, "dev": True, "multi_service": True, "service": "claude"})
    page.evaluate("""() => {
      window.pywebview.api.logout = () => {
        window.__pushUsage({...window.__initial, login_complete:true, service:'codex', account:{email:''}});
        return 'codex';
      };
    }""")
    page.click("#who")
    page.click("#btn-logout")
    assert page.locator("#who-text").inner_text() == "Codex"
    assert page.locator("#acct-service").text_content() == "Codex"
    assert page.locator("#acct-name").text_content() == ""
    assert page.locator("#acct-email").text_content() == ""
    assert not page.locator("#acct-menu").is_visible()
    assert not page.locator("#scr-out").is_visible()
    assert page.evaluate("window.__closeCalls") == 0
    page.evaluate("() => { window.pywebview.api.logout = () => 'none'; }")
    page.click("#who")
    page.click("#btn-logout")
    assert page.evaluate("window.__closeCalls") == 1


def test_no_account_hides_email_line(open_page):
    page = open_page(_initial(NO_HISTORY))
    assert not page.locator("#who").is_visible()


def test_dev_service_heading_keeps_dev_label(open_page):
    initial = {**_initial(NO_HISTORY), "limits": [], "logged_out": True, "dev": True, "multi_service": True}
    page = open_page(initial, ready=_OUT_READY)
    assert page.locator("#out-heading").inner_text() == "[개발용] 서비스 연결"


def test_preview_enables_codex_without_dev(open_page):
    initial = {**_initial(NO_HISTORY), "limits": [], "logged_out": True, "preview": True, "multi_service": True}
    page = open_page(initial, ready=_OUT_READY)
    assert page.locator("#out-heading").inner_text() == "[검증용] 서비스 연결"
    assert page.locator("#btn-codex").is_enabled()
    assert not page.locator("#btn-codex .soon").is_visible()


@pytest.mark.parametrize("multi_service", [True, False])
def test_official_codex_button_follows_python_flag(open_page, multi_service):
    # 정식 Windows는 Codex를 켜고, 정식 macOS는 "준비 중"으로 둔다. 둘 다 "개발용" 표시는 없다.
    initial = {**_initial(NO_HISTORY), "limits": [], "logged_out": True, "multi_service": multi_service}
    page = open_page(initial, ready=_OUT_READY)
    assert page.locator("#out-heading").inner_text() == "서비스 연결"
    assert page.locator("#btn-codex").is_enabled() is multi_service
    assert page.locator("#btn-codex .soon").is_visible() is not multi_service


def test_logged_out_opens_login_screen(open_page):
    initial = {**_initial(NO_HISTORY), "limits": [], "logged_out": True}
    page = open_page(initial, ready=_OUT_READY)
    assert page.locator("#out-title").inner_text() == "서비스를 선택하세요"
    assert page.locator("#out-foot-text").inner_text() == "로그아웃됨"
    assert page.locator("#btn-login").inner_text() == "Claude로 로그인"
    assert page.locator("#btn-codex").is_disabled()
    assert "준비 중" in page.locator("#btn-codex").inner_text()
    assert page.evaluate("window.__switchCalls") == 0
    page.click("#btn-login")
    assert page.evaluate("[window.__switchCalls, window.__closeCalls]") == [1, 1]


def test_dev_codex_button_and_limits(open_page):
    initial = {**_initial(NO_HISTORY), "limits": [], "logged_out": True, "dev": True, "multi_service": True}
    page = open_page(initial, ready=_OUT_READY)
    assert page.locator("#btn-codex").is_enabled()
    assert not page.locator("#btn-codex .soon").is_visible()
    page.click("#btn-codex")
    assert page.evaluate("window.__connection") == ["codex", False]
    assert page.evaluate("window.__switchCalls") == 0
    page.evaluate("data => window.__pushUsage(data)", {
        "limits": LIMITS[:2], "login_complete": True, "service": "codex", "account": ACCOUNT, "history": NO_HISTORY,
    })
    assert page.locator("#head .v2-title").inner_text() == "[개발용] Codex 사용량"
    assert page.locator("#chart").is_visible()
    assert page.locator("#forecast").is_visible()
    assert page.locator("#daily .bar.none").count() == 7
    assert page.locator(".ring").count() == 2
    page.evaluate("window.__pushUsage({service:'claude',limits:[]})")
    assert page.locator(".ring").count() == 2


def test_dev_popup_reopened_during_login_accepts_success(open_page):
    initial = {**_initial(NO_HISTORY), "limits": [], "logged_out": True, "dev": True, "multi_service": True}
    page = open_page(initial, ready=_OUT_READY)
    update = {"limits": LIMITS, "history": NO_HISTORY, "login_complete": True, "account": ACCOUNT}
    page.evaluate("data => window.__pushUsage(data)", update)
    assert page.locator("#scr-usage").is_visible()
    assert page.locator("#who").is_visible()


def test_waiting_shows_connecting_then_usage_arrives(open_page):
    initial = {**_initial(NO_HISTORY), "limits": []}
    page = open_page(initial, ready=_OUT_READY)
    assert page.locator("#out-title").inner_text() == "연결하는 중이에요"
    assert not page.locator("#btn-login").is_visible()
    assert not page.locator("#btn-codex").is_visible()
    page.evaluate(f"window.__pushUsage({json.dumps({'limits': LIMITS, 'history': NO_HISTORY})})")
    assert page.locator("#scr-usage").is_visible()
    assert page.locator(".ring").count() == 2


def test_back_from_settings_goes_to_login_screen_when_logged_out(open_page):
    initial = {**_initial(NO_HISTORY), "limits": [], "logged_out": True, "screen": "settings", "settings": _SETTINGS}
    page = open_page(initial, ready="!document.getElementById('scr-set').hidden")
    page.click("#btn-back")
    assert page.locator("#scr-out").is_visible()


def test_settings_shows_version_and_opens_releases(open_page):
    initial = {**_initial(NO_HISTORY), "screen": "settings", "settings": _SETTINGS, "version": "9.8.7"}
    page = open_page(initial, ready="!document.getElementById('scr-set').hidden")

    assert page.locator(".about").inner_text() == "AI Usage Widget v9.8.7 · GitHub"
    page.click("#btn-releases")
    assert page.evaluate("window.__releasesCalls") == 1
    assert not page.evaluate("location.hash"), "팝업 안에서 링크로 이동했다"


_SETTINGS = {
    "theme": "light", "language": "ko", "refresh_seconds": 60, "tray_icon_style": "donut",
    "style_labels": {"donut": "도넛 게이지"}, "style_previews": {}, "language_options": {"ko": "한국어"},
    "show_autostart": False, "autostart_enabled": False, "reset_alert_enabled": True,
    "show_opacity": False, "opacity": 100,
}


def test_short_screen_shrinks_window(open_page):
    # 본문이 창 높이만큼 늘어나 있어서, 예전엔 내용이 적은 화면도 창이 줄지 않고 아래가 비었다.
    initial = {**_initial(NO_HISTORY), "limits": [], "logged_out": True}
    page = open_page(initial, ready=_OUT_READY)
    page.wait_for_function("window.__resizeCalls.length > 0")
    delta = page.evaluate("window.__resizeCalls[0]")
    assert delta < -40, "내용보다 큰 창이 줄어들지 않았다"
    page.set_viewport_size({"width": 360, "height": 410 + int(delta)})
    body = page.evaluate("(() => { const b = document.querySelector('#scr-out .scr-body'); return [b.scrollHeight, b.clientHeight]; })()")
    assert body[0] <= body[1] + 1, "줄인 높이에서 내용이 잘린다"


def test_mini_button_hidden_where_there_is_no_strip(open_page):
    page = open_page(_initial(NO_HISTORY))  # strip_visible 없음 = macOS

    assert not page.locator("#btn-mini").is_visible()


def test_mini_button_shows_strip_state_and_toggles_it(open_page):
    initial = _initial(NO_HISTORY)
    initial["strip_visible"] = True
    page = open_page(initial)
    mini = page.locator("#btn-mini")

    assert mini.is_visible()
    assert "on" in mini.get_attribute("class")
    # 켜져 있으면 파란색(--accent). 공통 버튼 색 규칙에 덮이지 않는지 실제 색으로 본다.
    assert mini.evaluate("e => getComputedStyle(e).color") == "rgb(59, 130, 246)"
    mini.click()
    page.wait_for_function("!document.getElementById('btn-mini').classList.contains('on')")
    mini.click()
    page.wait_for_function("document.getElementById('btn-mini').classList.contains('on')")
