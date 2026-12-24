"""사용량 갱신·시작 실패가 error.log에 남는지 확인한다.

예전엔 실패 내용이 메모리에만 있어서, 사용량이 0%에 멈췄다는 제보가 와도 원인을 알 수 없었다.
데이터 폴더는 conftest가 임시 폴더로 바꿔 둔다.
"""

import pytest

from usage_widget import error_log, main, runtime
from usage_widget.paths import error_log_path


@pytest.fixture(autouse=True)
def fresh_log(monkeypatch):
    monkeypatch.setattr(error_log, "_last_detail", {})
    monkeypatch.setattr(runtime, "official_codex", False)


def _lines():
    path = error_log_path()
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def test_repeated_failure_is_logged_once_until_recovered():
    for _ in range(3):
        error_log.log_failure("refresh", RuntimeError("network down"))
    error_log.log_failure("refresh", RuntimeError("timeout"))
    error_log.log_recovered("refresh")
    error_log.log_recovered("refresh")
    error_log.log_failure("refresh", RuntimeError("network down"))

    lines = _lines()
    assert [line.split(" ", 3)[3] for line in lines] == [
        "refresh: RuntimeError: network down",
        "refresh: RuntimeError: timeout",
        "refresh: recovered",
        "refresh: RuntimeError: network down",
    ]
    assert lines[0].split(" ")[2] == f"v{main.__version__}"


def test_recovered_without_failure_writes_nothing():
    error_log.log_recovered("refresh")
    assert not error_log_path().exists()


def test_log_keeps_only_last_lines():
    for i in range(error_log._LOG_MAX_LINES + 5):
        error_log.log_failure("refresh", RuntimeError(f"entry {i}"))
    lines = _lines()
    assert len(lines) == error_log._LOG_MAX_LINES
    assert lines[-1].endswith(f"entry {error_log._LOG_MAX_LINES + 4}")


def test_manual_refresh_failure_and_recovery_are_logged(monkeypatch):
    monkeypatch.setattr(main, "_logged_out", False)
    for name in ("_update_icon", "_record_history", "push_usage_update", "_notify_limit_thresholds", "_notify_limit_resets"):
        monkeypatch.setattr(main, name, lambda *args, **kwargs: None)

    def fail():
        raise RuntimeError("chrome did not start")

    monkeypatch.setattr(main, "_fetch_with_relogin", fail)
    assert main._manual_refresh(icon=None) is None
    monkeypatch.setattr(main, "_fetch_with_relogin", lambda: "usage")
    assert main._manual_refresh(icon=None) == "usage"

    assert [line.split(" ", 3)[3] for line in _lines()] == [
        "manual_refresh: RuntimeError: chrome did not start",
        "manual_refresh: recovered",
    ]


def test_startup_retries_are_logged(monkeypatch):
    monkeypatch.setattr(runtime, "service", "claude")
    monkeypatch.setattr(main, "has_saved_session", lambda: True)
    monkeypatch.setattr(main, "_STARTUP_RETRY_DELAYS", (0, 0))
    results = [RuntimeError("offline"), RuntimeError("offline"), "usage"]

    def fetch(before_login=None):
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(main, "_fetch_with_relogin", fetch)
    assert main._initial_fetch(splash=None) == "usage"
    assert [line.split(" ", 3)[3] for line in _lines()] == ["startup: RuntimeError: offline"]


def test_display_failure_does_not_mark_refresh_recovered():
    # 화면 전달만 실패한 뒤 조회가 성공해도 "refresh: recovered"가 찍히면 안 된다.
    error_log.log_failure("display_popup", RuntimeError("window gone"), channel="display")
    error_log.log_recovered("refresh")
    error_log.log_recovered("display_popup", channel="display")

    assert [line.split(" ", 3)[3] for line in _lines()] == [
        "display_popup: RuntimeError: window gone",
        "display_popup: recovered",
    ]


def test_popup_push_failure_is_logged(monkeypatch):
    from usage_widget import webui
    from usage_widget.fetcher import LimitInfo, UsageData

    class _BrokenWindow:
        def evaluate_js(self, script):
            raise RuntimeError("webview bridge closed")

    monkeypatch.setitem(webui._singleton_windows, "usage", _BrokenWindow())
    monkeypatch.setattr(webui, "_history_to_dict", lambda history_error: {})
    webui.push_usage_update(UsageData(10, 20, [LimitInfo("session", 10, None)]))

    assert [line.split(" ", 3)[3] for line in _lines()] == ["display_popup: RuntimeError: webview bridge closed"]


def test_codex_read_logs_why_the_stream_ended():
    import io
    from types import SimpleNamespace

    from usage_widget import codex_fetcher

    server = codex_fetcher._Server(SimpleNamespace(stdout=io.BytesIO(b"not json\n")))
    assert server.messages.get(timeout=5) is None
    assert len(_lines()) == 1 and _lines()[0].split(" ", 3)[3].startswith("codex_read: JSONDecodeError:")
