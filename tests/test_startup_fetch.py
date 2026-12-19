"""main.py의 시작할 때 첫 사용량 조회(_initial_fetch)를 확인한다.

1. 세션이 없으면 서비스 선택 전까지 브라우저를 열지 않는다.
2. 일시적인 오류(네트워크 미연결, 5xx 등)는 간격을 두고 다시 시도한다 -- 예전엔
   한 번만 실패해도 앱이 "실행할 수 없습니다"를 띄우고 꺼졌다(자동 시작 직후
   Wi-Fi가 아직 안 붙은 경우 등).
3. 로그인 창을 닫은 경우는 다시 시도하지 않는다(로그인 창이 또 뜨면 안 된다).
"""

import pytest

from usage_widget import main, runtime
from usage_widget.fetcher import AccountInfo, SessionExpiredError, UsageData


@pytest.fixture(autouse=True)
def claude_only_official(monkeypatch):
    # Claude만 쓰는 정식 흐름(지금은 macOS)을 검사한다. Windows 정식은 Codex까지 쓰는
    # 여러 서비스 흐름이고, 그 흐름은 runtime.dev를 켠 테스트들이 같은 코드로 검사한다.
    monkeypatch.setattr(runtime, "official_codex", False)


@pytest.fixture
def fresh_state(monkeypatch):
    monkeypatch.setattr(main, "_logged_out", False)
    monkeypatch.setattr(main, "_account_info", None)
    monkeypatch.setattr(main, "close_splash", lambda splash: None)
    monkeypatch.setattr(main, "fetch_account_info", lambda: AccountInfo(email="someone@example.com"))
    monkeypatch.setattr(main, "_STARTUP_RETRY_DELAYS", (0, 0, 0, 0))


def _fetch_sequence(*results):
    """부를 때마다 results를 차례로 돌려준다. 예외 객체면 던진다."""
    calls = []

    def fetch():
        result = results[len(calls)]
        calls.append(1)
        if isinstance(result, Exception):
            raise result
        return result

    return fetch, calls


def test_no_session_waits_for_service_choice(monkeypatch, fresh_state):
    monkeypatch.setattr(main, "has_saved_session", lambda: False)
    monkeypatch.setattr(main, "login_and_save_session", lambda: pytest.fail("자동 로그인"))
    monkeypatch.setattr(main, "fetch_usage", lambda: pytest.fail("로그인 전 조회"))
    assert main._initial_fetch(splash=None) is None


def test_tray_opens_service_picker_without_session(monkeypatch, fresh_state):
    monkeypatch.setattr(main, "_logged_out", True)
    monkeypatch.setattr(main, "_previous_update_failed", False)
    opened = []
    monkeypatch.setattr(main, "_open_popup", lambda icon, screen: opened.append(screen))
    icon = _FakeIcon()
    main._announce_started(icon)
    assert icon.visible
    assert opened == ["usage"]


def test_cancel_claude_login_pauses_refresh(monkeypatch, fresh_state, tmp_path):
    monkeypatch.setattr(main, "session_state_path", lambda: tmp_path / "session_state.json")
    monkeypatch.setattr(main, "login_and_save_session", lambda: False)
    monkeypatch.setattr(main, "fetch_usage", lambda: pytest.fail("취소 후 조회"))
    monkeypatch.setattr(main, "_last_limit_percents", {})
    monkeypatch.setattr(main, "_update_icon", lambda icon: None)
    monkeypatch.setattr(main.threading.Thread, "start", lambda thread: thread.run())
    main._do_switch_account(None)
    assert main._logged_out


def test_dev_login_reports_usage_failure_without_exposing_error(monkeypatch, fresh_state, tmp_path):
    monkeypatch.setattr(main.runtime, "dev", True)
    monkeypatch.setattr(main, "session_state_path", lambda: tmp_path / "session_state.json")
    monkeypatch.setattr(main, "has_saved_session", lambda: False)
    monkeypatch.setattr(main, "login_and_save_session", lambda **kwargs: True)
    def fail(**kwargs):
        raise RuntimeError("private details")
    monkeypatch.setattr(main, "fetch_usage", fail)
    monkeypatch.setattr(main, "_last_limit_percents", {})
    monkeypatch.setattr(main, "_last_error", None)
    monkeypatch.setattr(main, "_update_icon", lambda icon: None)
    monkeypatch.setattr(main.threading.Thread, "start", lambda thread: thread.run())
    monkeypatch.setattr(main.Config, "load", lambda: main.Config(language="ko"))
    icon = _FakeIcon()
    main._do_switch_account(icon)
    assert icon.notifications == [main.i18n.t("connection.failed", "ko")]


def test_transient_error_is_retried(monkeypatch, fresh_state):
    usage = UsageData(session_percent=10, week_percent=20)
    fetch, calls = _fetch_sequence(RuntimeError("usage endpoint returned 503"), usage)
    monkeypatch.setattr(main, "has_saved_session", lambda: True)
    monkeypatch.setattr(main, "fetch_usage", fetch)

    assert main._initial_fetch(splash=None) is usage
    assert len(calls) == 2


def test_gives_up_after_five_attempts(monkeypatch, fresh_state):
    error = RuntimeError("usage endpoint returned 503")
    fetch, calls = _fetch_sequence(*([error] * 5))
    monkeypatch.setattr(main, "has_saved_session", lambda: True)
    monkeypatch.setattr(main, "fetch_usage", fetch)

    with pytest.raises(RuntimeError):
        main._initial_fetch(splash=None)
    assert len(calls) == 5


def test_closing_relogin_window_is_not_retried(monkeypatch, fresh_state):
    login_calls = []
    fetch, _ = _fetch_sequence(*([SessionExpiredError("expired")] * 5))
    monkeypatch.setattr(main, "has_saved_session", lambda: True)
    monkeypatch.setattr(main, "fetch_usage", fetch)
    monkeypatch.setattr(main, "login_and_save_session", lambda: login_calls.append(1) or False)

    with pytest.raises(main._LoginCancelledError):
        main._initial_fetch(splash=None)
    assert len(login_calls) == 1, f"로그인 창이 {len(login_calls)}번 떴다"


def test_first_failure_callback_runs_once(monkeypatch, fresh_state):
    """첫 실패 때 한 번만 불려야 한다 -- 스플래시를 닫고 트레이를 먼저 띄우는
    데 쓰므로, 실패할 때마다 불리면 트레이 아이콘이 여러 개 뜬다."""
    usage = UsageData(session_percent=10, week_percent=20)
    error = RuntimeError("net::ERR_INTERNET_DISCONNECTED")
    fetch, _ = _fetch_sequence(error, error, error, usage)
    monkeypatch.setattr(main, "has_saved_session", lambda: True)
    monkeypatch.setattr(main, "fetch_usage", fetch)
    first_failures = []

    assert main._initial_fetch(splash=None, on_first_failure=lambda: first_failures.append(1)) is usage
    assert len(first_failures) == 1


def test_first_failure_callback_not_called_on_success(monkeypatch, fresh_state):
    usage = UsageData(session_percent=10, week_percent=20)
    monkeypatch.setattr(main, "has_saved_session", lambda: True)
    monkeypatch.setattr(main, "fetch_usage", lambda: usage)
    first_failures = []

    main._initial_fetch(splash=None, on_first_failure=lambda: first_failures.append(1))
    assert first_failures == []


class _FakeIcon:
    def update_menu(self):
        pass

    def __init__(self):
        self.icon = None
        self.title = None
        self.notifications = []

    def notify(self, message, title):
        self.notifications.append(message)


def test_waiting_tray_shows_connecting_without_usage(monkeypatch, fresh_state):
    """연결을 기다리는 동안엔 사용량이 없다 -- 아이콘을 그리다 죽지 않고,
    열기 메뉴는 창 대신 알림만 띄워야 한다."""
    monkeypatch.setattr(main, "_startup_waiting", True)
    monkeypatch.setattr(main, "_latest_usage", None)
    opened = []
    monkeypatch.setattr(main, "show_usage_popup", lambda *a, **k: opened.append(1))
    strips = []
    monkeypatch.setattr(main, "update_strip", lambda state, on_click, on_close: strips.append(state))
    icon = _FakeIcon()

    main._update_icon(icon)
    main._on_open(icon, None)

    assert main.i18n.t("tray.tooltip_connecting", main.Config.load().language) in icon.title
    assert len(icon.notifications) == 1
    assert opened == []
    assert [s["state"] for s in strips] == ["connecting"]
