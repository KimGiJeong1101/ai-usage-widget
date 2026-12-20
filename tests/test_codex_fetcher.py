"""외부 로그인 없이 Codex 조회와 개발용 서비스 선택을 확인한다."""

import queue
import threading
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from usage_widget import codex_fetcher, main, paths, runtime, webui
from usage_widget.config import Config
from usage_widget.fetcher import AccountInfo, SessionExpiredError


def _limits():
    return {
        "secondary": {"windowDurationMins": 300, "usedPercent": 0, "resetsAt": 1800000000},
        "primary": {"windowDurationMins": 10080, "usedPercent": 72, "resetsAt": None},
    }


def test_window_order_and_local_time():
    usage = codex_fetcher._parse_usage(_limits())
    assert (usage.session_percent, usage.week_percent) == (0, 72)
    assert usage.limits[0].resets_at == datetime.fromtimestamp(1800000000)
    assert usage.limits[1].resets_at is None


@pytest.mark.parametrize("missing", [None, {}, {"windowDurationMins": 300}, {"usedPercent": 5}])
def test_missing_window_is_not_zero(missing):
    with pytest.raises(codex_fetcher.CodexError, match="codex.incomplete"):
        codex_fetcher._parse_usage({**_limits(), "secondary": missing})


def test_login_uses_default_browser_and_matching_completion(monkeypatch):
    server = object.__new__(codex_fetcher._Server)
    server.messages = queue.Queue()
    server.call = Mock(return_value={"authUrl": "https://auth.openai.com/", "loginId": "test"})
    browser = Mock()
    monkeypatch.setattr(codex_fetcher.os, "startfile", browser, raising=False)
    for login_id, success in [("previous", False), ("test", True)]:
        server.messages.put({"method": "account/login/completed", "params": {"loginId": login_id, "success": success}})
    server.login()
    browser.assert_called_once_with("https://auth.openai.com/")
    server.call.assert_called_once_with("account/login/start", {"type": "chatgpt"})


def test_widget_cancels_only_the_pending_browser_login(monkeypatch):
    server = object.__new__(codex_fetcher._Server)
    server.messages = queue.Queue()
    server.call = Mock(return_value={"authUrl": "https://chatgpt.com/", "loginId": "current"})
    cancel = threading.Event()
    monkeypatch.setattr(codex_fetcher.os, "startfile", lambda url: cancel.set(), raising=False)
    with pytest.raises(codex_fetcher.LoginCancelled):
        server.login(cancel)
    server.call.assert_called_with("account/login/cancel", {"loginId": "current"})


def test_timeout_cancels_only_pending_login(monkeypatch):
    server = object.__new__(codex_fetcher._Server)
    server.call = Mock(return_value={"authUrl": "https://chatgpt.com/", "loginId": "test"})
    server._wait = Mock(side_effect=queue.Empty)
    monkeypatch.setattr(codex_fetcher.os, "startfile", Mock(), raising=False)
    with pytest.raises(codex_fetcher.CodexError, match="codex.timeout"):
        server.login()
    server.call.assert_called_with("account/login/cancel", {"loginId": "test"})


def test_release_cannot_open_dev_auth(monkeypatch):
    monkeypatch.setattr(runtime, "dev", False)
    # Codex가 꺼진 정식 빌드(macOS)를 흉내 낸다. Windows 정식 경로는 test_runtime이 확인한다.
    monkeypatch.setattr(runtime, "official_codex", False)
    with pytest.raises(codex_fetcher.CodexError):
        codex_fetcher.fetch(allow_login=True)


@pytest.fixture
def dev(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "user_data_dir", lambda name, author: tmp_path / name)
    monkeypatch.setattr(runtime, "dev", True)
    monkeypatch.setattr(runtime, "service", "claude")
    for name in ("_latest_usage", "_account_info", "_last_error", "_history_error"):
        monkeypatch.setattr(main, name, None)
    monkeypatch.setattr(main, "_logged_out", False)
    monkeypatch.setattr(main, "_last_limit_percents", {})
    monkeypatch.setattr(main, "_limit_alert_levels", {})
    monkeypatch.setattr(main, "_update_icon", Mock())
    monkeypatch.setattr(main, "_open_popup", Mock())
    monkeypatch.setattr(main, "push_usage_update", Mock())
    monkeypatch.setattr(main, "fetch_account_info", lambda: pytest.fail("Claude 계정 조회"))
    monkeypatch.setattr(main, "fetch_usage", lambda: pytest.fail("Claude 사용량 조회"))
    monkeypatch.setattr(main, "login_and_save_session", lambda: pytest.fail("Claude 로그인"))
    paths.session_state_path().touch()
    usage = codex_fetcher._parse_usage(_limits())
    fetch = Mock(return_value=(usage, AccountInfo(email="", name="Codex")))
    monkeypatch.setattr(codex_fetcher, "fetch", fetch)
    return fetch


@pytest.mark.parametrize("service", ["claude", "codex"])
@pytest.mark.parametrize("outcome", ["cancel", "error", "success"])
def test_change_only_commits_verified_account(dev, monkeypatch, service, outcome):
    runtime.service = service
    Config(last_service=service).save()
    path = paths.session_state_path() if service == "claude" else codex_fetcher._home() / "auth.json"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b"old")
    previous = main._latest_usage = dev.return_value[0]
    account = main._account_info = AccountInfo(email="old@example.com")
    icon = Mock()

    def verify(candidate):
        assert path.read_bytes() == b"old"
        assert candidate.read_bytes() == b"new"
        if outcome == "error":
            raise RuntimeError("private details")
        return codex_fetcher._parse_usage(_limits())

    def sign_in(*, session_path, cancel):
        session_path.write_bytes(b"new")
        return outcome != "cancel"

    def connect(*, home, cancel, **kwargs):
        candidate = home / "auth.json"
        candidate.write_bytes(b"new")
        if outcome == "cancel":
            cancel.set()
        return verify(candidate), AccountInfo(email="new@example.com")

    dev.side_effect = connect
    monkeypatch.setattr(main, "login_and_save_session", sign_in)
    monkeypatch.setattr(main, "fetch_usage", lambda *, session_path: verify(session_path))
    monkeypatch.setattr(main, "fetch_account_info", lambda: AccountInfo(email="new@example.com"))
    main._connect_service(icon, service, change_account=True)
    assert runtime.service == Config.load().last_service == service
    if outcome == "success":
        assert path.read_bytes() == b"new"
        assert main._account_info.email == "new@example.com"
    else:
        assert path.read_bytes() == b"old"
        assert main._latest_usage is previous and main._account_info is account
        assert not main._logged_out and not paths.usage_history_path().exists()
        assert icon.notify.call_count == int(outcome == "error")
        assert "private details" not in str(icon.notify.call_args)


def test_codex_switch_restart_refresh_and_logout(dev, monkeypatch):
    icon = Mock()
    main._connect_service(icon, "codex")
    dev.assert_called_once_with(allow_login=False, change_account=False)
    assert Config.load().last_service == runtime.service == "codex"
    assert main._initial_fetch(None).week_percent == 72
    assert main._manual_refresh(icon).week_percent == 72
    assert dev.call_count == 3
    assert paths.usage_history_path().is_file()
    assert webui._history_to_dict(None)["outlook"]["weekly"]["percent"] == 72
    icon.notify.assert_not_called()
    home = codex_fetcher._home()
    home.mkdir()
    (home / "auth.json").touch()
    monkeypatch.setattr(main, "fetch_usage", lambda: dev.return_value[0])
    monkeypatch.setattr(main, "fetch_account_info", lambda: AccountInfo(email=""))
    main._do_logout(icon)
    assert not (home / "auth.json").exists()
    assert paths.session_state_path().exists()
    assert Config.load().last_service == runtime.service == "claude"
    assert not main._logged_out
    main._do_logout(icon)
    assert Config.load().last_service == "none"
    assert main._initial_fetch(None) is None
    main._open_popup.reset_mock()
    main._announce_started(icon)
    main._open_popup.assert_not_called()


def test_logout_claude_resumes_codex_without_browser(dev):
    home = codex_fetcher._home()
    home.mkdir()
    (home / "auth.json").touch()
    main._do_logout(Mock())
    assert not paths.session_state_path().exists()
    assert (home / "auth.json").exists()
    dev.assert_called_once_with(allow_login=False, change_account=False)
    assert runtime.service == Config.load().last_service == "codex"
    assert not main._logged_out


def test_dev_picker_only_on_first_start(dev):
    paths.session_state_path().unlink()
    icon = Mock()
    main._logged_out = True
    main._announce_started(icon)
    main._open_popup.assert_called_once()
    main._open_popup.reset_mock()
    runtime.service = Config.load().last_service
    main._announce_started(icon)
    main._open_popup.assert_not_called()


@pytest.mark.parametrize("service", ["claude", "codex"])
def test_expired_session_waits_for_click(dev, monkeypatch, service):
    runtime.service = service
    dev.side_effect = SessionExpiredError()
    monkeypatch.setattr(main, "fetch_usage", Mock(side_effect=SessionExpiredError()))
    assert main._manual_refresh(Mock()) is None
    assert main._logged_out and main._last_error == "session.expired"
    main._open_popup.assert_not_called()
    assert paths.session_state_path().exists()


def test_expired_other_service_does_not_open_browser(dev, monkeypatch):
    runtime.service = "codex"
    monkeypatch.setattr(main, "fetch_usage", Mock(side_effect=SessionExpiredError()))
    icon = Mock()
    main._do_logout(icon)
    assert runtime.service == "none" and main._logged_out
    assert main._last_error == "session.expired"
    assert paths.session_state_path().exists()
    icon.notify.assert_called_once()


def test_history_and_forecast_use_only_active_service(dev):
    now = datetime.now()
    claude_path = paths.usage_history_path()
    for service, start, end in [("claude", 10, 12), ("codex", 40, 55)]:
        runtime.service = service
        for minutes, percent in [(15, start), (0, end)]:
            limits = _limits()
            limits["secondary"].update(usedPercent=percent, resetsAt=(now + timedelta(hours=2)).timestamp())
            limits["primary"].update(usedPercent=percent, resetsAt=(now + timedelta(days=5)).timestamp())
            usage = codex_fetcher._parse_usage(limits)
            usage.fetched_at = now - timedelta(minutes=minutes)
            main._record_history(usage)
            assert main._history_error is None
    assert paths.usage_history_path() != claude_path
    assert claude_path.name == "usage_history.sqlite3"
    for service, delta, state in [("codex", 15, "reach"), ("claude", 2, "safe")]:
        runtime.service = service
        history = webui._history_to_dict(None)
        assert history["daily"][-1]["value"] == delta
        assert history["outlook"]["session"]["state"] == state
        assert not history["history_failed"]


def test_codex_alerts_do_not_repeat_or_reset_on_service_switch(dev, monkeypatch):
    icon = Mock()
    limits = _limits()
    limits["secondary"]["usedPercent"] = 85
    dev.return_value = (codex_fetcher._parse_usage(limits), AccountInfo(email="", name="Codex"))
    main._connect_service(icon, "codex")
    main._manual_refresh(icon)
    assert icon.notify.call_count == 1
    assert "Codex" in icon.notify.call_args.args[1]
    monkeypatch.setattr(main, "fetch_usage", lambda: codex_fetcher._parse_usage(_limits()))
    monkeypatch.setattr(main, "fetch_account_info", lambda: None)
    monkeypatch.setattr(main, "_last_account_info_attempt", 0)
    main._connect_service(icon, "claude")
    main._connect_service(icon, "codex")
    assert icon.notify.call_count == 1
    for percent in (90, 91, 1, 2):
        limits["secondary"]["usedPercent"] = percent
        dev.return_value = (codex_fetcher._parse_usage(limits), AccountInfo(email=""))
        main._manual_refresh(icon)
    assert icon.notify.call_count == 3
    assert "Codex" in icon.notify.call_args.args[1]


def test_return_to_claude_reuses_saved_session(dev, monkeypatch):
    icon = Mock()
    main._connect_service(icon, "codex")
    monkeypatch.setattr(main, "fetch_usage", Mock(return_value=main._latest_usage))
    monkeypatch.setattr(main, "fetch_account_info", Mock(return_value=AccountInfo(email="")))
    monkeypatch.setattr(main, "_record_history", Mock())
    monkeypatch.setattr(main, "_last_account_info_attempt", 0)
    main._connect_service(icon, "claude")
    assert Config.load().last_service == runtime.service == "claude"
    assert paths.session_state_path().exists()
    assert dev.call_count == 1


def test_preview_refresh_failure_preserves_history_and_recovers(dev, monkeypatch):
    monkeypatch.setattr(runtime, "dev", False)
    monkeypatch.setattr(runtime, "preview", True)
    icon = Mock()
    main._connect_service(icon, "codex")
    usage = main._latest_usage
    history = webui._history_to_dict(None)
    assert history["outlook"]["weekly"]["percent"] == 72
    dev.side_effect = codex_fetcher.CodexError("codex.failed")
    assert main._manual_refresh(icon) is None
    assert main._last_error == "codex.failed" and not main._logged_out
    assert main._latest_usage is usage
    assert webui._history_to_dict(None)["outlook"]["weekly"]["percent"] == 72
    dev.side_effect = None
    assert main._manual_refresh(icon) is usage
    assert main._last_error is None
    assert main._initial_fetch(None).week_percent == 72


@pytest.mark.parametrize("current,target", [("none", "codex"), ("claude", "codex"), ("codex", "claude")])
def test_failure_title_names_target(dev, monkeypatch, current, target):
    runtime.service = current
    icon = Mock()
    if current == "none":
        assert main._tray_title("ko") == "[개발용] 사용량 위젯"
    dev.side_effect = codex_fetcher.CodexError("codex.failed")
    monkeypatch.setattr(main, "fetch_usage", Mock(side_effect=RuntimeError()))
    main._connect_service(icon, target)
    assert target.capitalize() in icon.notify.call_args.args[1]
    assert runtime.service == current


def test_failure_keeps_previous_service(dev):
    dev.side_effect = codex_fetcher.CodexError("codex.incomplete")
    icon = Mock()
    main._connect_service(icon, "codex")
    assert Config.load().last_service == runtime.service == "claude"
    assert paths.session_state_path().exists()
    icon.notify.assert_called_once()


@pytest.mark.parametrize("service", ["claude", "codex"])
def test_startup_retries_without_login(dev, monkeypatch, service):
    runtime.service = service
    usage, account = dev.return_value
    monkeypatch.setattr(main, "_STARTUP_RETRY_DELAYS", (0, 0))
    if service == "claude":
        monkeypatch.setattr(main, "fetch_usage", Mock(side_effect=[RuntimeError(), usage]))
    else:
        dev.side_effect = [codex_fetcher.CodexError("codex.failed"), (usage, account)]
    waiting = Mock()
    assert main._initial_fetch(None, waiting) is usage
    waiting.assert_called_once()
    assert not main._logged_out


def test_codex_switch_prompts_only_when_needed(dev):
    def connect(*, allow_login, **kwargs):
        if not allow_login:
            raise SessionExpiredError()
        (kwargs["home"] / "auth.json").write_bytes(b"new")
        return dev.return_value

    dev.side_effect = connect
    main._connect_service(Mock(), "codex")
    assert codex_fetcher.auth_path().read_bytes() == b"new"
    assert runtime.service == "codex"
    assert main._pending_login is None


def test_expired_codex_does_not_start_claude(dev):
    runtime.service = "codex"
    dev.side_effect = SessionExpiredError("codex.expired")
    with pytest.raises(main._LoginCancelledError):
        main._initial_fetch(None)
