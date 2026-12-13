"""업데이트가 실패했을 때 "어느 단계에서, 왜" 실패했는지 알려주는지 확인한다.

보안 프로그램이 있는 PC에서는 인증서 검사(HTTPS 가로채기), 프록시 차단, 백신의
파일 차단 때문에 업데이트가 실패한다. 예전엔 원래 오류 문구만 보여 줘서 사용자가
무엇을 해야 할지 알 수 없었고, 기록도 남지 않았다.

실제 인터넷 요청·파일 교체는 하지 않는다. 기록 파일은 임시 폴더로 바꾼다.
"""

import ssl
import sys
from types import SimpleNamespace

import httpx
import pytest

from usage_widget import config as config_mod
from usage_widget import i18n, main, self_update


def _chained(outer_cls, inner):
    """httpx처럼 안쪽 예외를 감싸서 던진 예외를 만든다."""
    try:
        try:
            raise inner
        except BaseException as exc:
            raise outer_cls(str(exc)) from exc
    except outer_cls as exc:
        return exc


def _virus_error():
    """백신이 파일을 막았을 때의 오류(winerror 225). OSError의 네 번째 인자는
    Windows에서만 winerror로 채워져서, macOS CI에서도 같게 시험하려고 속성으로 넣는다."""
    exc = OSError(22, "virus")
    exc.winerror = 225
    return exc


def _status_error(code, headers=None):
    request = httpx.Request("GET", "https://api.github.com/")
    response = httpx.Response(code, headers=headers or {}, request=request)
    return httpx.HTTPStatusError(f"{code}", request=request, response=response)


@pytest.mark.parametrize(
    "exc, expected",
    [
        (_chained(httpx.ConnectError, ssl.SSLCertVerificationError("certificate verify failed")), "certificate"),
        (httpx.ProxyError("proxy refused"), "blocked"),
        (_status_error(407), "blocked"),
        (_status_error(403), "blocked"),
        # GitHub 요청 한도 초과도 403이지만, 방화벽이 막은 것이 아니다.
        (_status_error(403, {"x-ratelimit-remaining": "0"}), "other"),
        (httpx.ConnectError("network is unreachable"), "network"),
        (httpx.ReadTimeout("timed out"), "network"),
        (PermissionError(13, "Access is denied"), "permission"),
        (_virus_error(), "permission"),
        (ValueError("bad zip"), "other"),
        # 단계 정보로 감싸도 안쪽 원인으로 가른다.
        (self_update.UpdateStepError("save", PermissionError(13, "denied")), "permission"),
    ],
)
def test_classify_error(exc, expected):
    if isinstance(exc, self_update.UpdateStepError):
        # apply_update()처럼 raise ... from exc로 감싼 상태를 만든다.
        exc.__cause__ = exc.original
    assert self_update.classify_error(exc) == expected


@pytest.fixture
def log_path(monkeypatch, tmp_path):
    path = tmp_path / "update.log"
    monkeypatch.setattr(self_update, "update_log_path", lambda: path)
    return path


def test_log_keeps_only_last_lines(log_path):
    for i in range(self_update._LOG_MAX_LINES + 5):
        self_update.log_update_failure("check", f"entry {i}")

    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == self_update._LOG_MAX_LINES
    assert lines[-1].endswith(f"check: entry {self_update._LOG_MAX_LINES + 4}")
    assert lines[0].endswith("check: entry 5")


def test_describe_error_names_inner_cause():
    exc = _chained(httpx.ConnectError, ssl.SSLCertVerificationError("certificate verify failed"))

    text = self_update.describe_error(exc)

    assert text.startswith("certificate ConnectError < SSLCertVerificationError")


@pytest.fixture
def frozen_exe(monkeypatch, tmp_path):
    exe = tmp_path / "ClaudeUsageWidget.exe"
    exe.write_bytes(b"old")
    monkeypatch.setattr(self_update, "can_self_update", lambda: True)
    monkeypatch.setattr(self_update, "_current_exe_path", lambda: exe)
    monkeypatch.setattr(self_update, "_download_new_exe", lambda: b"new")
    return exe


def test_apply_update_reports_download_stage(monkeypatch, frozen_exe):
    def fail():
        raise httpx.ConnectError("network is unreachable")

    monkeypatch.setattr(self_update, "_download_new_exe", fail)

    with pytest.raises(self_update.UpdateStepError) as info:
        self_update.apply_update()
    assert info.value.stage == "download"


def test_apply_update_reports_save_stage(monkeypatch, tmp_path, frozen_exe):
    # 없는 폴더 안의 exe라고 하면 새 파일을 쓸 수 없다(백신이 막았을 때와 같은 자리).
    monkeypatch.setattr(self_update, "_current_exe_path", lambda: tmp_path / "missing" / "ClaudeUsageWidget.exe")

    with pytest.raises(self_update.UpdateStepError) as info:
        self_update.apply_update()
    assert info.value.stage == "save"


# 교체 도우미 배치 파일은 Windows 전용 인코딩(mbcs)으로 저장해서, 다른 OS에서는 저장 단계에서
# 먼저 실패한다. 자동 업데이트 자체가 Windows에서만 돈다.
@pytest.mark.skipif(sys.platform != "win32", reason="자동 업데이트는 Windows 전용")
def test_apply_update_reports_launch_stage(monkeypatch, frozen_exe):
    def fail(*args, **kwargs):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(self_update.subprocess, "Popen", fail)

    with pytest.raises(self_update.UpdateStepError) as info:
        self_update.apply_update()
    assert info.value.stage == "launch"


class _FakeIcon:
    def __init__(self):
        self.notifications = []

    def update_menu(self):
        pass

    def notify(self, message, title):
        self.notifications.append(message)


class _SyncThread:
    def __init__(self, target, daemon=None):
        self._target = target

    def start(self):
        self._target()


@pytest.fixture
def tray_state(monkeypatch, tmp_path, log_path):
    monkeypatch.setattr(config_mod, "config_path", lambda: tmp_path / "config.json")
    monkeypatch.setattr(main, "threading", SimpleNamespace(Thread=_SyncThread))
    monkeypatch.setattr(main, "_update_available_version", None)
    monkeypatch.setattr(main, "_update_in_progress", False)
    monkeypatch.setattr(main, "_update_checking", False)
    monkeypatch.setattr(main, "_update_notified_versions", set())
    opened = []
    monkeypatch.setattr(main.webbrowser, "open", opened.append)
    return opened


def test_update_failure_names_stage_and_cause(monkeypatch, tray_state, log_path):
    def fail():
        error = self_update.UpdateStepError("save", PermissionError(13, "Access is denied"))
        error.__cause__ = error.original
        raise error

    monkeypatch.setattr(main, "can_self_update", lambda: True)
    monkeypatch.setattr(main, "apply_update", fail)
    icon = _FakeIcon()

    main._start_update(icon)

    expected = i18n.t(
        "notify.update_failed_stage_msg",
        "ko",
        stage=i18n.t("update.stage.save", "ko"),
        cause=i18n.t("update.cause.permission", "ko"),
    )
    assert icon.notifications[-1] == expected
    assert " save: permission PermissionError" in log_path.read_text(encoding="utf-8")
    assert tray_state == [main.RELEASES_URL], "실패해도 직접 받을 수 있게 릴리즈 페이지를 열어야 한다"
    assert main._update_in_progress is False


def test_manual_check_certificate_failure(monkeypatch, tray_state, log_path):
    def fail():
        raise _chained(httpx.ConnectError, ssl.SSLCertVerificationError("certificate verify failed"))

    monkeypatch.setattr(main, "check_for_update", fail)
    icon = _FakeIcon()

    main._on_update_click(icon, item=None)

    assert icon.notifications == [
        i18n.t("notify.check_failed_msg", "ko", cause=i18n.t("update.cause.certificate", "ko"))
    ]
    assert " check: certificate ConnectError" in log_path.read_text(encoding="utf-8")


class _StopLoop(Exception):
    pass


def test_background_check_failure_is_logged_without_notification(monkeypatch, tray_state, log_path):
    def fail():
        raise httpx.ConnectError("network is unreachable")

    def stop(_seconds):
        raise _StopLoop

    monkeypatch.setattr(main, "check_for_update", fail)
    monkeypatch.setattr(main.time, "sleep", stop)
    icon = _FakeIcon()

    with pytest.raises(_StopLoop):
        main._update_check_loop(icon)

    assert icon.notifications == []
    assert " check: network ConnectError" in log_path.read_text(encoding="utf-8")
