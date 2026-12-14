"""Windows의 미니 모드 띠(webui.update_strip 등)와 트레이 쪽 연결(main._update_icon,
"미니 모드" 메뉴)을 가짜 창·가짜 아이콘으로 확인한다. 실제 창은 띄우지 않는다.

설정 파일은 tmp_path로 바꿔서, 개발 PC의 실제 config.json을 건드리지 않는다."""

import json
import sys
from datetime import datetime
from types import SimpleNamespace

import pytest

from usage_widget import config as config_mod
from usage_widget import main, webui
from usage_widget.config import Config
from usage_widget.fetcher import LimitInfo, UsageData
from usage_widget.tray_icon import build_icon_image, build_logo_image


@pytest.fixture(autouse=True)
def temp_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config_mod, "config_path", lambda: tmp_path / "config.json")
    monkeypatch.setattr(webui, "_strip_state", {"state": "connecting"})
    monkeypatch.setattr(webui, "_strip_on_click", None)
    monkeypatch.setattr(webui, "_strip_on_close", None)


def _set_config(**values):
    def mutate(config):
        for key, value in values.items():
            setattr(config, key, value)

    Config.modify(mutate)


class _FakeIcon:
    def __init__(self):
        self.icon = None
        self.title = None
        self.menu_updates = 0

    def update_menu(self):
        self.menu_updates += 1


class _FakeStripWindow:
    def __init__(self, x=0, y=0):
        self.x, self.y = x, y
        self.scripts = []
        self.resizes = []

    def evaluate_js(self, script):
        self.scripts.append(script)

    def resize(self, width, height, fix_point=None):
        self.resizes.append((width, height, fix_point))


@pytest.fixture
def strip_window(monkeypatch):
    """_singleton_windows에 가짜 띠 창을 넣어 둔다(끝나면 원래대로)."""
    window = _FakeStripWindow()
    monkeypatch.setitem(webui._singleton_windows, "strip", window)
    return window


# ---- main._update_icon: 띠가 켜져 있으면 트레이는 로고, 사용량은 띠로 ----


SESSION_RESET = datetime(2026, 12, 13, 17, 30)
WEEK_RESET = datetime(2026, 12, 18, 9, 0)


@pytest.fixture
def tray_state(monkeypatch):
    monkeypatch.setattr(main, "_logged_out", False)
    monkeypatch.setattr(main, "_startup_waiting", False)
    monkeypatch.setattr(main, "_last_error", None)
    limits = [
        LimitInfo(kind="weekly_all", percent=93, resets_at=WEEK_RESET),
        LimitInfo(kind="session", percent=31, resets_at=SESSION_RESET),
    ]
    monkeypatch.setattr(main, "_latest_usage", UsageData(session_percent=31, week_percent=93, limits=limits))
    strips = []
    monkeypatch.setattr(main, "update_strip", lambda state, on_click, on_close: strips.append(state))
    return strips


def test_windows_tray_shows_logo_and_strip_gets_usage(monkeypatch, tray_state):
    monkeypatch.setattr(main, "_IS_WINDOWS", True)
    icon = _FakeIcon()

    main._update_icon(icon)

    assert icon.icon.tobytes() == build_logo_image().tobytes()
    # 리셋 시각은 세션·주간이 각자 자기 한도의 것이어야 한다(서로 바뀌면 안 됨).
    assert tray_state == [{
        "state": "usage", "session": 31, "week": 93, "failed": False,
        "session_resets_at": int(SESSION_RESET.timestamp() * 1000),
        "week_resets_at": int(WEEK_RESET.timestamp() * 1000), "language": "ko",
    }]
    # 툴팁에는 여전히 사용량이 나온다.
    assert "31" in icon.title and "93" in icon.title


def test_strip_has_no_reset_time_before_session_starts(monkeypatch, tray_state):
    """세션을 아직 안 써서 리셋 시각이 없으면 None(띠는 남은 시간을 안 보임)."""
    monkeypatch.setattr(main, "_IS_WINDOWS", True)
    limits = [LimitInfo(kind="session", percent=0, resets_at=None)]
    monkeypatch.setattr(main, "_latest_usage", UsageData(session_percent=0, week_percent=10, limits=limits))

    main._update_icon(_FakeIcon())

    assert tray_state[0]["session_resets_at"] is None
    # 주간 한도 정보가 없어도 None이 되고 띠 상태를 만드는 데 실패하지 않는다.
    assert tray_state[0]["week_resets_at"] is None


def test_strip_marks_failed_refresh_and_logged_out(monkeypatch, tray_state):
    monkeypatch.setattr(main, "_IS_WINDOWS", True)
    monkeypatch.setattr(main, "_last_error", "timeout")
    main._update_icon(_FakeIcon())
    monkeypatch.setattr(main, "_logged_out", True)
    main._update_icon(_FakeIcon())

    assert tray_state[0]["failed"] is True
    assert tray_state[1] == {"state": "logged_out", "language": "ko"}


def test_windows_tray_draws_usage_again_when_strip_is_off(monkeypatch, tray_state):
    """띠를 끄면 사용량을 한눈에 볼 곳이 없어지므로, 트레이 아이콘이 다시 사용량을 그린다."""
    monkeypatch.setattr(main, "_IS_WINDOWS", True)
    _set_config(strip_visible=False, tray_icon_style="big_number")
    icon = _FakeIcon()

    main._update_icon(icon)

    assert icon.icon.tobytes() == build_icon_image(31, 93, style="big_number").tobytes()


def test_macos_tray_keeps_usage_icon(monkeypatch, tray_state):
    monkeypatch.setattr(main, "_IS_WINDOWS", False)
    _set_config(tray_icon_style="big_number")
    icon = _FakeIcon()

    main._update_icon(icon)

    assert icon.icon.tobytes() == build_icon_image(31, 93, style="big_number").tobytes()


# ---- 트레이 메뉴 "미니 모드" ----


class _SyncThread:
    """메뉴 콜백이 띄우는 데몬 스레드를 그 자리에서 바로 돌린다."""

    def __init__(self, target, daemon=None, **_kwargs):
        self._target = target

    def start(self):
        self._target()


def test_set_strip_visible_hides_shows_and_redraws_tray(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "hide_strip", lambda: calls.append("hide"))
    monkeypatch.setattr(main, "_update_icon", lambda icon: calls.append("redraw"))
    icon = _FakeIcon()

    assert main._set_strip_visible(icon) is False  # 기본은 켜짐이라 뒤집으면 꺼짐
    assert Config.load().strip_visible is False
    assert main._set_strip_visible(icon) is True
    assert main._set_strip_visible(icon, False) is False  # 띠의 × 버튼
    assert main._set_strip_visible(icon, False) is False

    # 끌 때만 창을 닫고, 매번 트레이 아이콘(로고/사용량)과 메뉴 체크 표시를 다시 그린다.
    assert calls == ["hide", "redraw", "redraw", "hide", "redraw", "hide", "redraw"]
    assert icon.menu_updates == 4


def test_menu_toggle_goes_through_set_strip_visible(monkeypatch):
    monkeypatch.setattr(main.threading, "Thread", _SyncThread)
    calls = []
    monkeypatch.setattr(main, "_set_strip_visible", lambda icon, visible=None: calls.append(visible))

    main._on_toggle_strip(_FakeIcon(), None)

    assert calls == [None]


# ---- webui.update_strip ----


def test_update_strip_does_nothing_outside_windows(monkeypatch):
    monkeypatch.setattr(webui, "_IS_WINDOWS", False)
    created = []
    monkeypatch.setattr(webui, "_focus_or_create", lambda *a, **k: created.append(1))

    webui.update_strip({"state": "usage", "session": 1, "week": 2}, on_click=lambda: None, on_close=lambda: None)

    assert created == []


def test_update_strip_remembers_state_but_creates_nothing_when_turned_off(monkeypatch):
    monkeypatch.setattr(webui, "_IS_WINDOWS", True)
    _set_config(strip_visible=False)
    created = []
    monkeypatch.setattr(webui, "_focus_or_create", lambda *a, **k: created.append(1))
    state = {"state": "usage", "session": 5, "week": 6}

    webui.update_strip(state, on_click=lambda: None, on_close=lambda: None)

    assert created == []
    assert webui._strip_state == state


def test_update_strip_creates_window_without_stealing_focus(monkeypatch):
    monkeypatch.setattr(webui, "_IS_WINDOWS", True)
    created = []
    monkeypatch.setattr(webui, "_focus_or_create", lambda key, create, **kw: created.append((key, kw)))

    webui.update_strip({"state": "connecting"}, on_click=lambda: None, on_close=lambda: None)

    assert created == [("strip", {"bring_existing": False})]


def test_update_strip_pushes_state_to_open_window(monkeypatch, strip_window):
    monkeypatch.setattr(webui, "_IS_WINDOWS", True)
    state = {"state": "usage", "session": 12, "week": 34, "failed": False, "language": "en"}

    webui.update_strip(state, on_click=lambda: None, on_close=lambda: None)

    assert strip_window.scripts == [f"window.__pushStrip && window.__pushStrip({json.dumps(state)})"]


class _FakeUser32:
    """띠 창의 확장 스타일을 돌려주고 SetWindowPos 호출을 기록한다(macOS CI에도 windll이 없으므로 통째로 바꾼다)."""

    def __init__(self, ex_style):
        self.ex_style = ex_style
        self.set_window_pos = []

    def GetWindowLongW(self, hwnd, index):
        assert index == webui._GWL_EXSTYLE
        return self.ex_style

    def SetWindowPos(self, *args):
        self.set_window_pos.append(args)


@pytest.mark.parametrize("topmost, restored", [(False, True), (True, False)])
def test_update_strip_restores_topmost_only_when_lost(monkeypatch, strip_window, topmost, restored):
    # 2026-12-13에 띠의 '항상 위'가 꺼져 다른 창 뒤로 숨은 적이 있다. 갱신마다 꺼져 있으면 다시 걸고,
    # 켜져 있으면 건드리지 않는다(매번 걸면 겹친 사용량 팝업 위로 띠가 튀어 올라온다).
    monkeypatch.setattr(webui, "_IS_WINDOWS", True)
    strip_window.native = SimpleNamespace(Handle=SimpleNamespace(ToInt32=lambda: 4321))
    user32 = _FakeUser32(0x8010080 | (webui._WS_EX_TOPMOST if topmost else 0))
    monkeypatch.setattr(webui, "ctypes", SimpleNamespace(windll=SimpleNamespace(user32=user32)))

    webui.update_strip({"state": "usage"}, on_click=lambda: None, on_close=lambda: None)

    expected = [(4321, webui._HWND_TOPMOST, 0, 0, 0, 0, webui._SWP_RESTORE_TOPMOST)] if restored else []
    assert user32.set_window_pos == expected
    # 순서만 바꾸고 위치·크기·포커스는 그대로 둬야 한다(NOSIZE 0x1, NOMOVE 0x2, NOACTIVATE 0x10).
    assert webui._SWP_RESTORE_TOPMOST & 0x13 == 0x13


@pytest.mark.skipif(sys.platform != "win32", reason="실제 Win32 창으로 확인한다")
def test_restore_strip_topmost_on_real_window():
    # 상수·플래그 값이 실제 Windows에서 '항상 위'를 되살리는지, 빈 tkinter 창으로 확인한다.
    import ctypes
    import tkinter as tk

    user32 = ctypes.windll.user32
    root = tk.Tk()
    try:
        root.geometry("80x30+0+0")
        root.attributes("-topmost", True)
        root.update()
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        user32.SetWindowPos(hwnd, ctypes.c_void_p(-2), 0, 0, 0, 0, 0x0013)  # HWND_NOTOPMOST: 다른 프로그램이 끈 상황
        assert not user32.GetWindowLongW(hwnd, webui._GWL_EXSTYLE) & webui._WS_EX_TOPMOST

        webui._restore_strip_topmost(SimpleNamespace(native=SimpleNamespace(Handle=SimpleNamespace(ToInt32=lambda: hwnd))))
        for _ in range(20):  # ASYNCWINDOWPOS라 창 스레드가 메시지를 처리해야 반영된다
            root.update()
            if user32.GetWindowLongW(hwnd, webui._GWL_EXSTYLE) & webui._WS_EX_TOPMOST:
                break
        assert user32.GetWindowLongW(hwnd, webui._GWL_EXSTYLE) & webui._WS_EX_TOPMOST
    finally:
        root.destroy()


def test_strip_api_initial_data_has_latest_state(monkeypatch):
    monkeypatch.setattr(webui, "_IS_WINDOWS", True)
    # _glass_mode()는 Windows 빌드 번호를 읽는데, macOS CI에는 그 함수가 없다.
    monkeypatch.setattr(webui, "_glass_mode", lambda: None)
    _set_config(strip_visible=False)
    webui.update_strip({"state": "logged_out", "language": "ja"}, on_click=lambda: None, on_close=lambda: None)

    data = webui._StripApi().get_initial_data()

    assert data["state"] == {"state": "logged_out", "language": "ja"}


def test_strip_click_opens_popup(monkeypatch):
    monkeypatch.setattr(webui, "_IS_WINDOWS", True)
    monkeypatch.setattr(webui.threading, "Thread", _SyncThread)
    _set_config(strip_visible=False)
    clicks = []
    webui.update_strip({"state": "connecting"}, on_click=lambda: clicks.append(1), on_close=lambda: None)

    webui._StripApi().open_popup()

    assert clicks == [1]


def test_strip_close_button_calls_on_close(monkeypatch):
    monkeypatch.setattr(webui, "_IS_WINDOWS", True)
    monkeypatch.setattr(webui.threading, "Thread", _SyncThread)
    _set_config(strip_visible=False)
    closes = []
    webui.update_strip({"state": "connecting"}, on_click=lambda: None, on_close=lambda: closes.append(1))

    webui._StripApi().close_strip()

    assert closes == [1]


def _usage_api(on_toggle_strip):
    return webui._UsageApi(
        None, None, lambda: None, lambda dw, dh: None, lambda dh: None, 100, lambda p: None, "ko", "light", False,
        on_toggle_strip=on_toggle_strip,
    )


def test_popup_mini_button_toggles_strip_and_reports_state():
    toggles = []
    api = _usage_api(lambda: toggles.append(1) or False)

    assert api.get_initial_data()["strip_visible"] is True
    assert api.toggle_strip() is False
    assert toggles == [1]


def test_popup_mini_button_hidden_without_strip():
    """macOS처럼 띠가 없는 곳에서는 None을 보내 버튼을 숨긴다."""
    api = _usage_api(None)

    assert api.get_initial_data()["strip_visible"] is None
    assert api.toggle_strip() is None


def test_fit_width_keeps_right_edge_and_minimum(strip_window):
    webui._StripApi().fit_width(162.4)
    webui._StripApi().fit_width(10)

    assert [(w, h) for w, h, _ in strip_window.resizes] == [(162, webui._STRIP_HEIGHT), (webui._STRIP_MIN_WIDTH, webui._STRIP_HEIGHT)]
    assert all(fix & webui.FixPoint.EAST for _, _, fix in strip_window.resizes)


def test_drag_end_saves_position(strip_window):
    strip_window.x, strip_window.y = 300, 640

    webui._StripApi().drag_ended()

    config = Config.load()
    assert (config.strip_x, config.strip_y) == (300, 640)


def test_hide_strip_destroys_window(monkeypatch, strip_window):
    destroyed = []
    monkeypatch.setattr(webui, "_safe_destroy", destroyed.append)

    webui.hide_strip()

    assert destroyed == [strip_window]


# ---- 띠 위치 ----


def test_strip_starts_above_tray_without_saved_position(monkeypatch):
    monkeypatch.setattr(webui, "_position_near_tray", lambda w, h: (1700, 990, True))

    assert Config.load().strip_x is None
    assert webui._strip_position(190) == (1700, 990)


def test_strip_uses_saved_position_when_on_screen(monkeypatch):
    _set_config(strip_x=200, strip_y=300)
    monkeypatch.setattr(webui, "_position_near_tray", lambda w, h: (1700, 990, True))
    monkeypatch.setattr(webui, "_point_on_screen", lambda x, y: True)
    monkeypatch.setattr(webui, "_monitor_work_area", lambda x, y: (0, 0, 1920, 1040))

    assert webui._strip_position(190) == (200, 300)


def test_strip_saved_position_is_pushed_back_into_work_area(monkeypatch):
    """예전(높이 34) 띠를 작업표시줄에 붙여 둔 자리면, 커진 띠의 아래쪽이 작업표시줄
    밑으로 들어가지 않게 위로 올린다. 오른쪽으로 넘쳐도 안으로 당긴다."""
    _set_config(strip_x=1800, strip_y=1040 - 34)
    monkeypatch.setattr(webui, "_point_on_screen", lambda x, y: True)
    checked = []
    monkeypatch.setattr(webui, "_monitor_work_area", lambda x, y: checked.append((x, y)) or (0, 0, 1920, 1040))

    assert webui._strip_position(270) == (1920 - 270, 1040 - webui._STRIP_HEIGHT)
    # 띠가 놓인 모니터를 띠의 가운데 점으로 찾는다.
    assert checked == [(1800 + 135, 1040 - 34 + webui._STRIP_HEIGHT // 2)]


def test_strip_saved_position_on_second_monitor_uses_that_monitor(monkeypatch):
    """왼쪽 보조 모니터(음수 좌표)에 둔 띠는 그 모니터의 작업 영역 기준으로 맞춘다."""
    _set_config(strip_x=-500, strip_y=1050)
    monkeypatch.setattr(webui, "_point_on_screen", lambda x, y: True)
    monkeypatch.setattr(webui, "_monitor_work_area", lambda x, y: (-1280, 0, 0, 1000))

    assert webui._strip_position(270) == (-500, 1000 - webui._STRIP_HEIGHT)


def test_strip_saved_position_kept_when_work_area_unknown(monkeypatch):
    _set_config(strip_x=200, strip_y=300)
    monkeypatch.setattr(webui, "_point_on_screen", lambda x, y: True)
    monkeypatch.setattr(webui, "_monitor_work_area", lambda x, y: None)

    assert webui._strip_position(270) == (200, 300)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 모니터 정보 API")
def test_monitor_work_area_reads_real_monitor():
    """실제 API로 주 모니터 작업 영역을 읽는다. ctypes 구조체·인자가 틀리면 None이 된다."""
    work = webui._monitor_work_area(1, 1)

    assert work is not None
    left, top, right, bottom = work
    assert right > left and bottom > top
    assert webui._monitor_work_area(-100000, -100000) is None


def test_strip_falls_back_when_saved_position_is_off_screen(monkeypatch):
    """모니터를 빼서 저장된 자리가 화면 밖이 되면 트레이 위 기본 자리로 돌아온다."""
    _set_config(strip_x=5000, strip_y=300)
    monkeypatch.setattr(webui, "_position_near_tray", lambda w, h: (1700, 990, True))
    checked = []
    monkeypatch.setattr(webui, "_point_on_screen", lambda x, y: checked.append((x, y)) or False)

    assert webui._strip_position(190) == (1700, 990)
    # 띠의 가운데 점으로 확인한다.
    assert checked == [(5000 + 95, 300 + webui._STRIP_HEIGHT // 2)]


# ---- 기타 ----


def test_focus_or_create_leaves_existing_strip_alone():
    class _Window:
        shown = 0

        def show(self):
            self.shown += 1

    existing = _Window()
    webui._singleton_windows["test-strip-existing"] = existing
    try:
        webui._focus_or_create("test-strip-existing", lambda: pytest.fail("만들면 안 됨"), bring_existing=False)
    finally:
        del webui._singleton_windows["test-strip-existing"]

    assert existing.shown == 0


def test_config_strip_defaults():
    config = Config.load()
    assert config.strip_visible is True
    assert (config.strip_x, config.strip_y) == (None, None)
