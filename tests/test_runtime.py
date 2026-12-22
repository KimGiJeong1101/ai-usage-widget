import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from usage_widget import autostart, main, paths, runtime, self_update, single_instance
from usage_widget.config import Config
from usage_widget.fetcher import LimitInfo, UsageData
from usage_widget.usage_history import UsageHistory


@pytest.fixture(autouse=True)
def restore_mode(monkeypatch):
    monkeypatch.setattr(runtime, "dev", False)


def test_paths_do_not_share_data(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "user_data_dir", lambda name, author: tmp_path / author / name)
    files = [paths.config_path, paths.session_state_path, paths.usage_history_path, paths.update_log_path, paths.error_log_path]
    runtime.configure([])
    for path in files:
        assert path().parent == tmp_path / "ClaudeUsageWidget" / "ClaudeUsageWidget"
        path().touch()
    runtime.configure(["--dev"])
    for path in files:
        assert path().parent == tmp_path / "ClaudeUsageWidget" / "ClaudeUsageWidgetDev"
        assert not path().exists()
        path().touch()
        path().unlink()
    runtime.configure([])
    assert all(path().exists() for path in files)


def test_dev_logout_preserves_normal_session_settings_and_history(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "user_data_dir", lambda name, author: tmp_path / name)
    monkeypatch.setattr(main, "_update_icon", lambda icon: None)
    monkeypatch.setattr(main, "_logged_out", False)
    monkeypatch.setattr(main, "_account_info", None)
    monkeypatch.setattr(main, "_last_limit_percents", {})
    monkeypatch.setattr(main, "_history_error", None)
    now = datetime.now()
    for args, language, percent in [([], "ko", 10), (["--dev"], "en", 30)]:
        runtime.configure(args)
        assert not main.has_saved_session()
        paths.session_state_path().touch()
        Config(language=language).save()
        main._record_history(UsageData(percent, 0, [LimitInfo("session", percent, None)], now))
        assert main._history_error is None
        assert UsageHistory(paths.usage_history_path())._samples("session", None, now) == [(now, percent, None)]

    main._do_logout(None)
    assert not main.has_saved_session()
    runtime.configure([])
    assert main.has_saved_session()
    assert Config.load().language == "ko"
    assert UsageHistory(paths.usage_history_path())._samples("session", None, now) == [(now, 10, None)]


def test_typo_stops_startup():
    with pytest.raises(SystemExit):
        runtime.configure(["--de"])


def test_preview_isolated_without_dev_switch(monkeypatch, tmp_path):
    from usage_widget import codex_fetcher

    monkeypatch.setattr(runtime, "preview", True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(paths, "user_data_dir", lambda name, author: tmp_path / name)
    monkeypatch.setattr(runtime, "service", "claude")
    runtime.configure([])
    assert not runtime.dev and runtime.multi_service()
    assert runtime.app_name() == "ClaudeUsageWidgetPreview"
    sock = MagicMock()
    monkeypatch.setattr(single_instance.socket, "socket", lambda *args: sock)
    monkeypatch.setattr(single_instance, "_lock_socket", None)
    assert single_instance._acquire_port()
    sock.bind.assert_called_once_with(("127.0.0.1", 48275))
    registry = MagicMock()
    monkeypatch.setattr(autostart, "_IS_WINDOWS", True)
    monkeypatch.setattr(autostart, "winreg", registry, raising=False)
    autostart.enable()
    assert registry.SetValueEx.call_args.args[1] == runtime.app_name()
    assert not self_update.can_self_update()
    assert not self_update.cleanup_stale_update_files()
    assert codex_fetcher._home().parent == tmp_path / runtime.app_name()
    assert codex_fetcher._executable().parent == tmp_path / "codex"
    with pytest.raises(codex_fetcher.CodexError, match="codex.unavailable"):
        codex_fetcher.fetch()
    Config(last_service="codex").save()
    assert Config.load().last_service == "codex"
    runtime.service = "codex"
    assert paths.usage_history_path().name == "codex_usage_history.sqlite3"


@pytest.mark.parametrize("windows", [True, False])
def test_official_build_enables_codex_only_on_windows(monkeypatch, tmp_path, windows):
    from usage_widget import codex_fetcher

    monkeypatch.setattr(runtime, "official_codex", windows)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(paths, "user_data_dir", lambda name, author: tmp_path / name)
    runtime.configure([])
    assert runtime.multi_service() is windows
    # Codex를 켜도 정식 데이터 폴더는 그대로라 기존 로그인·설정·기록이 남는다.
    assert runtime.app_name() == "ClaudeUsageWidget"
    if windows:
        assert codex_fetcher._home() == tmp_path / "ClaudeUsageWidget" / "codex"
        assert codex_fetcher._executable().parent == tmp_path / "codex"
    else:
        with pytest.raises(codex_fetcher.CodexError, match="codex.unavailable"):
            codex_fetcher._home()


def test_dev_exe_cannot_replace_or_clean_up_files(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(self_update, "_current_exe_path", lambda: pytest.fail("실행 파일 접근"))
    runtime.configure(["--dev"])
    assert not self_update.can_self_update()
    assert not self_update.cleanup_stale_update_files()


def test_autostart(monkeypatch):
    registry = MagicMock()
    registry.QueryValueEx.return_value = ("old", 1)
    monkeypatch.setattr(autostart, "_IS_WINDOWS", True)
    monkeypatch.setattr(autostart, "winreg", registry, raising=False)
    autostart.enable()
    assert registry.SetValueEx.call_args.args[1] == "ClaudeUsageWidget"
    runtime.configure(["--dev"])
    autostart.enable()
    args = registry.SetValueEx.call_args.args
    assert args[1] == "ClaudeUsageWidgetDev"
    entry = Path(__file__).resolve().parents[1] / "run.py"
    assert args[-1].endswith(f'"{entry}" --dev')
    assert autostart.is_enabled()
    assert registry.QueryValueEx.call_args.args[1] == args[1]
    autostart.disable()
    assert registry.DeleteValue.call_args.args[1] == args[1]
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    autostart.refresh_registered_path()
    assert registry.SetValueEx.call_args.args[-1] == f'"{sys.executable}" --dev'


def test_ports(monkeypatch):
    sock = MagicMock()
    monkeypatch.setattr(single_instance.socket, "socket", lambda *args: sock)
    monkeypatch.setattr(single_instance, "_lock_socket", None)
    for args, port in [([], 48273), (["--dev"], 48274)]:
        runtime.configure(args)
        assert single_instance._acquire_port()
        sock.bind.assert_called_with(("127.0.0.1", port))
