"""팝업 창들(사용량/설정/계정)을 담당하는 파일. tkinter가 아니라
pywebview로 만든다 -- 실제 화면(HTML/CSS/JS)은
usage_widget/assets/web/*.html에 있고, 이 파일은 그 화면과 파이썬 코드를
이어주는 다리 역할만 한다(창을 만들고, 위치를 잡고, 각 화면이 호출하는
js_api 객체를 준비하는 것).

## 스레드에 대해

pywebview는 webview.start()를 부르기 전에 창이 최소 하나는 이미 만들어져
있어야 하고, 그 호출은 자신을 부른 스레드를 그 자리에서 멈추게 만든다 --
tkinter의 "숨겨진 root 창 하나 만들어두고 mainloop() 돌리기"와 같은
구조다. tkinter와 다른 점: pywebview의 create_window()/destroy()는
"어느 스레드에서 불러도 안전하다"고 공식적으로 문서화돼 있다(실제로도
확인함: webview.start()가 메인 스레드를 멈추고 있는 동안, 다른
백그라운드 스레드에서 새 창을 만들어도 프로그램이 안 죽는다). 그래서
pystray의 메뉴 콜백에서 root.after(...) 같은 걸 거치지 않고 팝업을
바로 열 수 있다.
"""

import base64
import ctypes
import io
import json
import os
import sys
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import webview
from webview.window import FixPoint

from usage_widget import __version__, autostart, error_log, i18n, runtime
from usage_widget.config import DEFAULT_THEME, THEMES, Config
from usage_widget.fetcher import AccountInfo, LimitInfo, UsageData
from usage_widget.paths import usage_history_path
from usage_widget.tray_icon import DEFAULT_STYLE, STYLES, build_icon_image
from usage_widget.update_check import RELEASES_URL
from usage_widget.usage_history import Outlook, UsageHistory

_ASSET_DIR = Path(__file__).parent / "assets" / "web"
_IS_WINDOWS = sys.platform == "win32"

if _IS_WINDOWS:
    # 팝업 창들이 쓰는 WebView2(임베디드 Edge 브라우저 엔진)는 기본적으로
    # GPU 하드웨어 가속을 쓴다. 그런데 그래픽 드라이버가 불안정한 PC에서는,
    # 특히 자동 업데이트로 여러 팝업 창을 한꺼번에 닫았다가 새 프로세스가
    # 곧바로 다시 여러 개를 새로 띄우는 순간처럼 GPU 컨텍스트를 짧은
    # 시간에 여러 번 만들었다 없앴다 하면, 이게 그래픽 드라이버 쪽
    # 블루스크린(SYSTEM_SERVICE_EXCEPTION, dxgmms2.sys 등)의 방아쇠가 될
    # 수 있다는 실사용 보고가 있었다(원래 드라이버 자체가 불안정했던
    # 게 근본 원인으로 보이지만, 이 앱이 그 상황을 건드릴 가능성 자체를
    # 없애기로 함). 이 앱의 화면은 단순한 텍스트/도형뿐이라 GPU 가속의
    # 이득이 거의 없어서, 아예 꺼서 위험을 없앤다.
    # WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS는 pywebview가 아니라 WebView2
    # 런타임 자체가 직접 읽는 환경변수라서, 창을 만들기 전인 지금(이
    # 모듈이 로드되는 시점)에 미리 설정해둬야 한다.
    os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--disable-gpu")

_root_window: Optional[webview.Window] = None


def init_gui() -> None:
    """pywebview가 start()를 실행하기 전에 필요로 하는, 화면에 안 보이는
    숨겨진 창을 하나 만들어둔다. 이 창은 앱이 살아있는 내내 계속 존재한다.
    이 창을 없애는 것(아래 shutdown_gui 참고)이 곧 앱을 진짜로 종료시키는
    방법이다 -- pywebview를 뒤에서 돌리고 있는 창 관련 라이브러리는 "마지막
    창이 닫히면" 자기도 같이 종료되기 때문이다."""
    global _root_window
    if _root_window is None:
        _root_window = webview.create_window("root", html="<html></html>", hidden=True)


def run_gui_loop() -> None:
    webview.start()


def shutdown_gui() -> None:
    """숨겨진 root 창을 없애야 pywebview의 내부 반복문(native loop)이
    끝난다. 그런데 이것만으로는, 그 시점에 마침 열려 있던 사용량/설정/계정
    팝업들은 전혀 안 건드려진다 -- 그 팝업들은 완전히 별개의 창이라서,
    "종료"를 눌러도 화면에 그대로 남아있는(주인 없이 붕 떠버린) 버그가
    실제로 보고된 적이 있다. 그래서 root 창을 없애기 전에, 열려 있는
    팝업들을 먼저 전부 닫아야 화면에서 진짜로 다 사라진다."""
    global _shutting_down
    _shutting_down = True
    with _singleton_dict_lock:
        windows = list(_singleton_windows.values())
    for window in windows:
        _safe_destroy(window)
    if _root_window is not None:
        _root_window.destroy()


def _screen_size() -> Optional[tuple]:
    if not _IS_WINDOWS:
        return None
    user32 = ctypes.windll.user32
    return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def _cursor_pos() -> Optional[tuple]:
    if not _IS_WINDOWS:
        return None

    class _Point(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    pt = _Point()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def _position_near_cursor(width: int, height: int) -> tuple:
    """팝업을 클릭한 위치 근처에 띄우되, 화면 가장자리 중 커서와 가까운
    쪽 반대 방향으로 열리게 한다 -- 예전 tkinter 버전의 플라이아웃과
    이유가 같다: 이 팝업은 마우스가 벗어나면 바로 닫히기 때문에, 뜨자마자
    커서 바로 아래에 있어야만 한다. 아직 이 위치 계산을 구현 안 한
    플랫폼(Windows가 아닌 경우)에서는 pywebview 자체의 기본 배치
    (None, None)로 대체된다.

    지금은 사용량 팝업의 실제 위치 계산으로는 _position_near_tray가 이
    함수를 대체했다(왜 바꿨는지는 그쪽 설명 참고) -- 이 함수는 작업표시줄의
    "작업 영역" 정보를 무슨 이유로든 못 읽어왔을 때 _position_near_tray가
    대신 쓰는 안전장치(폴백)로만 남아있다."""
    cursor = _cursor_pos()
    screen = _screen_size()
    if cursor is None or screen is None:
        return None, None
    cursor_x, cursor_y = cursor
    screen_w, screen_h = screen
    gap = 24

    y = cursor_y - height + gap if cursor_y > screen_h / 2 else cursor_y - gap
    x = cursor_x - width + gap if cursor_x > screen_w / 2 else cursor_x - gap
    x = max(0, min(x, screen_w - width))
    y = max(0, min(y, screen_h - height))
    return int(x), int(y)


_SPI_GETWORKAREA = 0x0030


def _work_area() -> Optional[tuple]:
    """Windows가 "작업표시줄을 뺀 나머지 사용 가능한 화면 영역"으로 정해둔
    사각형 범위를 돌려준다 -- 창을 최대화했을 때 작업표시줄 밑으로 안
    들어가게 하려고 Windows 자신도 쓰는 바로 그 값이다. "작업표시줄은 항상
    화면 맨 아래에 있고, 화면 전체 크기(GetSystemMetrics)에서 그만큼
    빼면 된다"고 무작정 가정하는 대신 이 값을 직접 읽어오기 때문에,
    작업표시줄이 어느 쪽(위/아래/왼쪽/오른쪽)에 도킹돼 있든, 자동 숨김
    상태든, 어느 모니터가 주 모니터든 상관없이 _position_near_tray가 잘
    동작한다."""
    if not _IS_WINDOWS:
        return None

    class _Rect(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    rect = _Rect()
    if not ctypes.windll.user32.SystemParametersInfoW(_SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        return None
    return rect.left, rect.top, rect.right, rect.bottom


def _macos_menubar_position(width: int, height: int) -> Optional[tuple]:
    """macOS용으로 _position_near_tray와 같은 역할을 하려는 최선의
    시도(best-effort)다: 화면 오른쪽 위(메뉴바 상태 아이콘들, 이 앱의
    트레이 아이콘도 포함돼서 모여있는 곳) 근처에 앵커(고정)한다. 이건
    macOS의 네이티브 메뉴바 드롭다운(와이파이, 제어 센터, 배터리 등)이
    커서를 따라가지 않고 항상 메뉴바 바로 아래에서 열리는 것과 같은
    원리다.

    **미검증** -- 이걸 테스트해볼 실제 Mac이 아직 없었다. AppKit(macOS의
    화면 그리기 라이브러리)의 좌표계는 Windows와 달리 화면 왼쪽 "아래"가
    원점(0,0)이다(Windows는 왼쪽 "위"가 원점). 아래 코드에서 이 차이를
    뒤집어서, pywebview의 create_window()가 모든 플랫폼에서 공통으로
    기대하는 "왼쪽 위가 원점인" (x, y) 좌표로 맞춰주려고 하는데, 바로 이
    좌표 뒤집기 계산 부분이 실제 Mac에서 검증했을 때 고쳐야 할 가능성이
    가장 높은 부분이다."""
    if _IS_WINDOWS:
        return None
    try:
        from AppKit import NSScreen
    except ImportError:
        return None
    screen = NSScreen.mainScreen()
    if screen is None:
        return None
    full = screen.frame()
    visible = screen.visibleFrame()  # 메뉴바(그리고 독Dock이 화면에 붙어 있다면 그것도) 뺀 나머지 영역
    screen_w, screen_h = full.size.width, full.size.height
    gap = 8

    menu_bar_bottom_from_top = screen_h - (visible.origin.y + visible.size.height)
    x = screen_w - width - gap
    y = menu_bar_bottom_from_top + gap
    x = max(0, min(x, screen_w - width))
    y = max(0, min(y, screen_h - height))
    return int(x), int(y)


def _position_near_tray(width: int, height: int) -> tuple:
    """팝업을 시스템 트레이/메뉴바 바로 옆에 앵커한다 -- Windows의 네이티브
    플라이아웃(볼륨/네트워크/배터리)이나 macOS의 와이파이/제어 센터가
    그러듯이, "클릭했을 때 커서가 우연히 어디 있었는지"가 아니라 트레이가
    실제로 있는 위치 옆에 붙인다. 지인 피드백: 원래 커서를 따라다니던
    방식은 일반적인 Windows 플라이아웃처럼 안 느껴진다고 함. 화면 크기만
    보고 추측하는 대신 작업표시줄의 실제 작업 영역에 앵커하면, 부수적으로
    예전 방식이 틀리던 경우들도 같이 고쳐진다 -- 작업표시줄이 아래쪽이
    아닌 다른 곳에 도킹돼 있는 경우라거나, 트레이 아이콘을 직접 클릭한 게
    아니라 우클릭 메뉴의 "열기" 항목으로 열어서 커서가 트레이 근처에
    전혀 없는 경우 등.

    (x, y, grow_upward)를 돌려준다 -- grow_upward는 나중에 이 창의 크기를
    키울 때 어느 방향으로 키우는 게 안전한지 알려주는 값이다(자세한
    사용처는 _box_vertical_resizer 참고). 아래 4가지 도킹 방향 중 3가지처럼
    창의 아래쪽 경계가 뭔가(대개는 작업표시줄)에 딱 붙어서 앵커됐다면
    True가 된다 -- 이럴 때 리사이즈가 원래 하던 대로 아래쪽으로 창을
    키우면 곧바로 그 작업표시줄을 침범하게 된다."""
    work = _work_area()
    screen = _screen_size()
    if work is None or screen is None:
        macos_pos = _macos_menubar_position(width, height)
        if macos_pos is not None:
            return (*macos_pos, False)  # 위쪽 메뉴바 밑에 앵커된 경우 -- 아래로 자라도 안전함
        return (*_position_near_cursor(width, height), False)

    left, top, right, bottom = work
    screen_w, screen_h = screen
    gap = 12
    grow_upward = True

    if bottom < screen_h:  # 작업표시줄이 아래쪽에 도킹 (압도적으로 가장 흔한 경우)
        x, y = right - width - gap, bottom - height - gap
    elif top > 0:  # 작업표시줄이 위쪽에 도킹
        x, y = right - width - gap, top + gap
        grow_upward = False  # 위쪽에 앵커됐으니 -- 아래로 자라는 게 오히려 작업표시줄에서 멀어지는 방향
    elif right < screen_w:  # 작업표시줄이 오른쪽에 도킹
        x, y = right - width - gap, bottom - height - gap
    elif left > 0:  # 작업표시줄이 왼쪽에 도킹
        x, y = left + gap, bottom - height - gap
    else:  # 작업표시줄 위치를 못 찾음 -- 화면 오른쪽 아래 구석으로 대신 배치
        x, y = screen_w - width - gap, screen_h - height - gap

    x = max(0, min(x, screen_w - width))
    y = max(0, min(y, screen_h - height))
    return int(x), int(y), grow_upward


def _position_centered(width: int, height: int) -> tuple:
    screen = _screen_size()
    if screen is None:
        return None, None
    screen_w, screen_h = screen
    return int((screen_w - width) / 2), int((screen_h - height) / 2)


_destroy_lock = threading.Lock()


def _safe_destroy(window: webview.Window) -> None:
    """창을 최대 한 번만 없앤다 -- 어떤 흐름에서는(예: 아주 빠르게 두 번
    클릭하는 경우) close_fn이 연달아 두 번 불릴 수도 있는데, 이렇게 하면
    두 번째 호출은 그냥 아무 일도 안 하고 넘어가서, 두 스레드가 동시에
    같은 창을 없애려다 충돌하는 걸 막아준다."""
    with _destroy_lock:
        if getattr(window, "_uw_destroyed", False):
            return
        window._uw_destroyed = True
    try:
        window.destroy()
    except Exception:
        pass


_PANEL_RADIUS = 20  # common.css의 --radius 값과 반드시 일치해야 함


def _round_corners(window: webview.Window, radius: int = _PANEL_RADIUS) -> None:
    """Win32 API를 이용해서, 네이티브 창 자체를 둥근 사각형 모양으로
    잘라낸다(클리핑).

    pywebview에서 Windows용 transparent=True 옵션은 사실 "페이지 자체의
    배경"만 투명하게 만들어줄 뿐이다(그래서 CSS가 Form의 배경색을 그
    너머로 비치게 할 수 있는 것뿐). 창 그 자체를 OS 차원에서 픽셀 단위로
    진짜 투명하게 만들어주는 건 아니다. 그래서 우리가 CSS로 둥글게 만든
    모서리 바깥쪽 부분은 여전히 불투명한 사각형 창의 일부로 남아있었고,
    그게 둥근 패널 뒤에서 각진 자국처럼 눈에 보이는 문제가 있었다. 창의
    실제 영역 자체를 잘라내면 그 모서리를 OS 차원에서 아예 없애버릴 수
    있어서, 이런 식으로 투명하게 "보이도록" 애쓸 필요가 없다. 덤으로
    transparent=True를 안 써도 돼서, pywebview가 원래 transparent가
    False일 때만 적용해주는 자연스러운 그림자 효과도 얻게 됐다.

    이 잘라낼 영역의 크기는 create_window에 넘긴 논리적인(logical)
    가로/세로 값이 아니라, 실제 물리적(physical) 픽셀 단위로 읽고
    계산해야 한다: pywebview는 내부적으로 모니터의 DPI(화면 배율) 값에
    따라 창의 진짜 네이티브 크기를 다시 스케일링한다(예: 125% 배율에서는
    360x400짜리 창이 실제로는 약 450x500 크기의 win32 창이 된다). 만약
    스케일 안 된 논리적 크기 그대로 계산하면, 잘라내는 영역이 실제 창보다
    작아져서, 100% 초과 배율의 화면에서는 여전히 각진 모서리가 살짝
    남아있게 된다. 창이 실제로 화면에 뜬 시점에 window.native.Size(그리고
    반지름도 같은 비율로)를 읽어오면, pywebview가 내부적으로 하는 배율
    계산을 우리가 또 따로 중복해서 할 필요가 없다."""
    if not _IS_WINDOWS:
        return

    def apply(*_args):
        try:
            hwnd = window.native.Handle.ToInt32()
            scale = ctypes.windll.user32.GetDpiForWindow(hwnd) / 96.0
            w, h = window.native.Size.Width, window.native.Size.Height
            r = int(radius * scale)
            region = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, r * 2, r * 2)
            ctypes.windll.user32.SetWindowRgn(hwnd, region, True)
        except Exception:
            pass

    window.events.shown += apply
    # 리사이즈 그립(모서리 손잡이, resize_by()/common.js 참고)으로 크기를
    # 바꾸면 window.native.Size가 실시간으로 바뀌는데, 이건 OS가 직접
    # 창 크기를 바꿔줄 때와 똑같은 효과다 -- 그래서 클리핑(잘라내기)도
    # 다시 적용해줘야, 처음 창이 떴을 때 크기 기준으로 잘려있던 둥근
    # 모서리가 새로 바뀐 크기에도 계속 맞게 유지된다.
    window.events.resized += apply


def _bring_to_foreground(window: webview.Window) -> None:
    """팝업 창을 pystray 콜백에서 바로 만들지 않고 항상 별도의 백그라운드
    스레드로 감싸서 만드는데(main.py의 스레딩 설명 참고), Windows 입장에서는
    이게 "포그라운드(foreground)에 떠 있지 않은 프로세스가 갑자기 새 창을
    띄운" 것으로 보인다. on_top=True라 화면에는 맨 위로 보이지만, 실제
    키보드 입력 포커스는 그대로 이전 창(예: 방금까지 쓰던 에디터)에 남아있는
    경우가 있었다 -- 그래서 팝업이 뜨자마자 ESC를 눌러도 안 먹히고, 팝업
    안을 한 번 클릭해서 포커스를 직접 넘겨줘야만 먹혔다.

    이걸 SetForegroundWindow로 바로 고치려고 하면, Windows가 "포그라운드를
    뺏으려는 백그라운드 프로세스"로부터 사용자를 보호하려고 일부러 막아버려서
    조용히 실패한다. 표준 우회법은 지금 포그라운드를 들고 있는 창의 입력
    스레드에 우리 스레드를 잠깐 "붙였다(AttachThreadInput)" 떼는 것이다 --
    이러면 Windows가 두 스레드를 "같은 입력을 다루는 사이"로 보고
    SetForegroundWindow를 허용해준다."""
    if not _IS_WINDOWS:
        return
    try:
        user32 = ctypes.windll.user32
        hwnd = window.native.Handle.ToInt32()
        fg_hwnd = user32.GetForegroundWindow()
        fg_pid = ctypes.c_ulong()
        fg_thread = user32.GetWindowThreadProcessId(fg_hwnd, ctypes.byref(fg_pid))
        cur_thread = ctypes.windll.kernel32.GetCurrentThreadId()
        user32.AttachThreadInput(cur_thread, fg_thread, True)
        user32.SetForegroundWindow(hwnd)
        user32.AttachThreadInput(cur_thread, fg_thread, False)
    except Exception:
        pass


def _force_foreground(window: webview.Window) -> None:
    """새로 만든 창이 처음 화면에 뜨는 시점(shown 이벤트)에 _bring_to_foreground를
    걸어준다. 이미 떠 있던 창을 다시 불러오는 경우(_focus_or_create의
    existing.show() 경로)는 shown이 다시 발생하지 않으므로, 그쪽은 이 함수가
    아니라 _bring_to_foreground를 직접 불러야 한다 -- 안 그러면 "이미 열려있는
    설정 창을 트레이 메뉴로 다시 불러왔을 때" 똑같이 포커스를 못 받는, 이걸
    처음 고쳤던 것과 같은 문제가 그 경로에서만 재발한다."""
    if not _IS_WINDOWS:
        return
    window.events.shown += lambda *_args: _bring_to_foreground(window)


_GWL_EXSTYLE = -20
_WS_EX_LAYERED = 0x00080000
_LWA_ALPHA = 0x2


def _apply_window_opacity(window: webview.Window, percent: int) -> None:
    """페이지 일부분만 CSS opacity로 흐리게 만드는 게 아니라, Win32의
    WS_EX_LAYERED + SetLayeredWindowAttributes API를 이용해서 네이티브
    창 "전체"를 반투명하게 만든다. 이전에 한 번 시도했던 방식은 CSS
    ::before 오버레이로 사용량 카드의 색깔 있는 배경/테두리만 흐리게
    했었는데(글자는 또렷하게 남기려고 일부러 그렇게 함) -- 그건 원하는
    결과가 아니었다: 카톡(KakaoTalk)의 반투명 채팅창처럼, 글자까지
    포함해서 창 전체가 하나의 유리판처럼 흐려져야 한다는 요청이었다.
    진짜 창 자체를 "레이어(층)"로 다루면, 그 창이 그리는 모든 픽셀이
    뒤에 있는 화면과 섞여서 표현되는데, 이게 그 효과를 낼 수 있는 유일한
    방법이다."""
    if not _IS_WINDOWS:
        return
    try:
        hwnd = window.native.Handle.ToInt32()
        percent = min(100, max(40, int(percent)))
        alpha = round(percent / 100 * 255)
        user32 = ctypes.windll.user32
        ex_style = user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, ex_style | _WS_EX_LAYERED)
        user32.SetLayeredWindowAttributes(hwnd, 0, alpha, _LWA_ALPHA)
    except Exception:
        pass


def _apply_initial_opacity(window: webview.Window, percent: int) -> None:
    """_round_corners와 똑같은 DPI/타이밍 이유 때문에: window.native는
    창이 실제로 화면에 뜨기 전까지는 안정적으로 쓸 수가 없다. 그래서
    저장해둔 투명도 값(100%가 아닌 경우)을 처음 적용할 때도 창이 뜨는
    이벤트를 기다렸다가 한다. 나중에 슬라이더를 움직여서 실시간으로
    값이 바뀔 때는 이미 창이 뜬 지 한참 지난 뒤라서, 그때는 그냥
    _apply_window_opacity를 바로 부르면 된다."""
    if not _IS_WINDOWS or percent >= 100:
        return

    def apply(*_args):
        _apply_window_opacity(window, percent)

    window.events.shown += apply


# pywebview의 WinForms(.NET의 창 그리기 방식) 백엔드는 프레임이 없는
# 창으로 바꾸기 "전에" 먼저 Form.Size(창 크기)를 설정한다(winforms.py 안을
# 보면, 창 생성 코드 위쪽에서 Size를 정하고, FormBorderStyle을 None으로
# 바꾸는 건 그 뒤에 일어난다). 그런데 WinForms는 테두리 스타일이 바뀌어도
# ClientSize(테두리를 뺀 실제 내용 영역 크기)는 그대로 유지하려고 한다.
# 그 결과, 나중에 테두리/제목표시줄이 없어지고 나면, 그만큼(원래 있었을
# 테두리 두께만큼)이 그냥 통째로 사라져서 창이 우리가 요청한 크기보다
# 항상 작게 뜬다 -- 여러 크기로 직접 테스트해서 확인함: 항상 정확히
# 가로 16px, 세로 39px씩 작아진다(이 숫자는 Windows의 일반적인
# 비클라이언트 영역 크기와 얼추 맞다: 좌우 리사이즈 테두리 약 8px씩,
# 제목표시줄+위쪽 테두리 약 31px). 이건 화면 배율(DPI) 100%에서만
# 확인했다 -- 테두리 크기도 보통 DPI에 따라 같이 커지므로, 다른 배율
# 에서는 이 고정 보정값이 살짝 안 맞을 수도 있지만, 아예 보정을 안 하는
# 것보다는 훨씬 정확할 것이다. 창을 만들 때 요청하는 크기에 미리 이만큼
# 더해두면, 실제로 생기는 창 크기가 CSS로 설계해둔 크기와 맞아떨어져서,
# 예상보다 작은 창 안에 내용물이 조용히 잘려나가는 일이 없어진다.
_WINFORMS_SIZE_FUDGE = (16, 39)

# common.css의 --bg(라이트/다크)와 같은 값이어야 한다.
_WINDOW_BG = {"light": "#FFFFFF", "dark": "#1E1F23"}


def _glass_mode() -> Optional[str]:
    """뒤가 흐리게 비치는 유리 효과를 쓸 수 있으면 모서리 모양("square"/"round"),
    못 쓰면 None. Windows 10 1803(빌드 17134)부터 아크릴 효과가 있다.

    Windows 10은 아크릴이 창을 늘 네모로 칠해서, _round_corners로 모서리를
    잘라 내도 잘린 바깥에 네모난 흐림 자국이 남는다(직접 시험해서 확인함).
    그래서 Windows 10에서는 OS 자체의 알림 센터처럼 각진 모서리로 두고,
    OS가 둥근 모서리를 직접 그려 주는 Windows 11(빌드 22000~)만 둥글게 한다.
    macOS는 아직 확인하지 않아서 예전 모양 그대로 둔다."""
    if not _IS_WINDOWS:
        return None
    build = sys.getwindowsversion().build
    if build < 17134:
        return None
    return "round" if build >= 22000 else "square"


class _AccentPolicy(ctypes.Structure):
    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]


class _CompositionAttrData(ctypes.Structure):
    _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p), ("SizeOfData", ctypes.c_size_t)]


_ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
_WCA_ACCENT_POLICY = 19
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWCP_ROUND = 2


def _apply_glass(window: webview.Window, mode: str) -> None:
    """창 뒤를 흐리게 비치게 한다(아크릴). transparent=True로 만든 창이라
    WebView2 바탕은 이미 투명하고, 여기서 폼 바탕을 검정으로 칠하면 DWM이 그
    부분을 "비어 있음"으로 보고 흐림을 보여 준다. 색은 아크릴 쪽(GradientColor)에
    거의 넣지 않고 페이지의 CSS 바탕(반투명)으로 낸다 -- 그래야 테마를 바꿀 때
    네이티브 쪽을 다시 손대지 않아도 된다.

    SetWindowCompositionAttribute는 문서화되지 않은 API라 실패해도 앱이 멈추면
    안 된다. 실패하면 창은 투명한 바탕에 CSS 반투명 패널만 남는다."""

    def apply(*_args):
        try:
            from System.Drawing import Color  # pythonnet, Windows 전용

            window.native.BackColor = Color.Black
            hwnd = window.native.Handle.ToInt32()
            policy = _AccentPolicy(_ACCENT_ENABLE_ACRYLICBLURBEHIND, 2, 0x01000000, 0)
            data = _CompositionAttrData(
                _WCA_ACCENT_POLICY, ctypes.cast(ctypes.pointer(policy), ctypes.c_void_p), ctypes.sizeof(policy)
            )
            ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
            if mode == "round":
                # Windows 11에서 OS가 둥근 모서리를 그리게 한다(Windows 10에서는 무시됨).
                # 이 PC가 Windows 10이라 실제 모양은 아직 확인하지 못했다.
                pref = ctypes.c_int(_DWMWCP_ROUND)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, _DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(pref), ctypes.sizeof(pref)
                )
        except Exception:
            pass

    window.events.shown += apply


def _system_prefers_dark() -> bool:
    """Windows "앱 모드"가 다크인지. WebView2 안의 CSS(prefers-color-scheme)도
    바로 이 설정을 따르기 때문에, 창 바탕색도 같은 기준으로 맞춘다. 작업표시줄
    색("Windows 모드")과는 별개의 설정이다."""
    if not _IS_WINDOWS:
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        ) as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def _resolved_theme(theme: str) -> str:
    if theme in ("light", "dark"):
        return theme
    return "dark" if _system_prefers_dark() else "light"


def _new_window(
    title: str,
    page: str,
    js_api,
    width: int,
    height: int,
    position: tuple,
    glass: Optional[str] = None,
    focus: bool = True,
    min_size: tuple = (200, 100),
) -> webview.Window:
    """팝업들은 서로 완전히 독립적이다 -- 사용량 팝업과 스플래시를
    동시에 띄워둘 수 있고, 각자 따로 닫을 수 있다.

    창 바탕색(background_color)을 테마에 맞추는 이유: 페이지(HTML)가 다
    그려지기 전 아주 잠깐 네이티브 창의 바탕색이 보이는데, 다크 모드에서 이게
    흰색이면 팝업을 열 때마다 하얗게 번쩍인다.

    glass는 _glass_mode()의 값이다. 주면 창 뒤가 흐리게 비치는 유리 창으로
    만든다(_apply_glass). 이때는 페이지 바탕이 투명해야 해서 transparent=True로
    만들고, 아크릴이 모서리 잘라 내기와 맞지 않아 _round_corners는 쓰지 않는다.

    focus=False는 늘 떠 있는 미니 모드 띠용이다. 뜰 때도, 눌렀을 때도 다른 앱의
    포커스를 가져오지 않는다(pywebview가 WS_EX_NOACTIVATE를 붙임). min_size의 기본값은
    pywebview의 기본값과 같다 -- 띠는 이보다 얇아야 해서 따로 넘긴다."""
    x, y = position
    background = _WINDOW_BG[_resolved_theme(Config.load().theme)]
    create_width, create_height = width, height
    if _IS_WINDOWS:
        create_width += _WINFORMS_SIZE_FUDGE[0]
        create_height += _WINFORMS_SIZE_FUDGE[1]
    window = webview.create_window(
        title,
        url=str(_ASSET_DIR / page),
        js_api=js_api,
        width=create_width,
        height=create_height,
        x=x,
        y=y,
        frameless=True,
        easy_drag=True,
        # shadow=True로 하면(transparent=False일 때) pywebview가
        # DwmExtendFrameIntoClientArea + DwmSetWindowAttribute를 호출해서
        # 네이티브 그림자를 만들어주는데, 이 두 번째 호출이 DWM(Windows의
        # 창 그리기 관리자)한테 "기본 비클라이언트 창 프레임을 다시
        # 그려라"라고 강제로 시키는 효과가 있다. 이게 우리가 SetWindowRgn
        # 으로 잘라낸 둥근 모서리와 충돌해서, 특히 창이 포커스를 받을 때
        # 위쪽 가장자리에 점선 테두리가 스치듯 나타나는 문제가 있었다.
        # 그럴 가치가 없어서 -- 네이티브 그림자 없이 두는 게 둥근 모서리를
        # 깔끔하게 유지해준다.
        shadow=False,
        on_top=True,
        resizable=False,
        # Windows에서는 대신 아래 _round_corners()로 진짜 둥근 모서리를
        # 만든다(왜 여기서 transparent=True를 못 믿는지는 그 함수의 설명
        # 참고). 다른 플랫폼은 아직 검증을 안 해봐서, 일단 예전 방식
        # 그대로 둔다.
        transparent=bool(glass) or not _IS_WINDOWS,
        background_color=background,
        focus=focus,
        min_size=min_size,
    )
    if glass:
        _apply_glass(window, glass)
    else:
        _round_corners(window)
    if focus:
        _force_foreground(window)
    return window


def _push_theme_to_open_popups(theme: str) -> None:
    """설정에서 테마를 바꿔 저장했을 때, 이미 열려 있는 다른 팝업(예: 고정해둔
    사용량 팝업)에도 바로 적용한다 -- 언어와 달리 테마는 화면 전체 색이 바뀌는
    거라, "다시 열어야 바뀐다"고 하면 한동안 팝업마다 색이 제각각이 된다."""
    with _singleton_dict_lock:
        windows = list(_singleton_windows.values())
    script = f"window.__applyTheme && window.__applyTheme({json.dumps(theme)})"
    for window in windows:
        try:
            window.evaluate_js(script)
        except Exception:
            pass


def reset_status_text(reset_at: Optional[datetime], lang: str) -> str:
    """아직 그 구간에서 한 번도 사용한 적이 없으면(예: 5시간 세션이 막
    리셋된 직후, 아직 다음 메시지를 보내기 전) API가 리셋 시각 값을
    안 내려준다.

    사용량 팝업은 이 문구를 Python에서 받지 않고 usage.html이 직접 계산한다
    (팝업을 고정해두면 시간이 흘러도 문구가 그대로 멈춰 있지 않게, 1분마다
    다시 계산하기 위해서). 이 함수는 트레이 알림처럼 Python이 직접 그리는
    곳에서만 쓴다 -- 두 곳의 문구 형식은 i18n.py/i18n.js의 "reset.*" 키로
    맞춰져 있다."""
    if reset_at is None:
        return i18n.t("reset.not_started", lang)
    delta = reset_at - datetime.now()
    total_minutes = max(int(delta.total_seconds()) // 60, 0)
    days, remainder = divmod(total_minutes, 24 * 60)
    hours, minutes = divmod(remainder, 60)
    if days:
        return i18n.t("reset.days", lang, days=days, hours=hours)
    return i18n.t("reset.hours", lang, hours=hours, minutes=minutes)


def _box_closer(box: list) -> Callable[[], None]:
    """나중에 box 리스트에 담기게 될 창을 없애주는, "닫기" 콜백 함수를
    만들어서 돌려준다. 이걸 js_api 객체의 속성(attribute)으로 직접 들고
    있는 게 아니라, 지역 변수인 리스트를 감싼 평범한 클로저(closure,
    함수가 자기 주변 변수를 계속 기억하고 있는 것) 형태로 만든 이유:
    이렇게 하면 js_api.close()가 창에 접근은 하면서도, js_api 객체
    자신은 그 창을 가리키는 참조를 절대 직접 들고 있지 않게 된다(이
    "서로를 참조하는 고리"가 왜 문제가 되는지는 _UsageApi의 설명 참고)."""
    return lambda: box and _safe_destroy(box[0])


_MIN_POPUP_SIZE = (260, 220)


def _box_resizer(box: list, size: list) -> Callable[[float, float], None]:
    """common.js의 드래그 손잡이(window.pywebview.api.resize_by)를 위한
    리사이즈 콜백을 만들어서 돌려준다. _box_closer와 똑같은 "box를 감싼
    클로저" 방식을 쓴다 -- js_api가 창을 직접 들고 있으면 안 되기
    때문이다(_UsageApi의 설명 참고). `size`는 지금 이 팝업의 [가로,
    세로] 크기를 논리적 픽셀 단위로 계속 기록해두는 값이다. 프레임 없는
    창은 OS가 제공하는 크기 조절 테두리가 없어서, 이 함수가 window.resize()
    를 부르는 유일한 통로다. 여기서 최소 크기 아래로는 안 줄어들게
    막아주는 이유는, 드래그를 계속하다가 팝업이 레이아웃을 감당 못 할
    만큼 작아지는 걸 막기 위해서다."""

    def _resize(dw: float, dh: float) -> None:
        if not box:
            return
        size[0] = max(_MIN_POPUP_SIZE[0], size[0] + dw)
        size[1] = max(_MIN_POPUP_SIZE[1], size[1] + dh)
        try:
            box[0].resize(int(size[0]), int(size[1]))
        except Exception:
            pass

    return _resize


def _login_position(width: int, height: int) -> tuple:
    strip = _strip_window() if _IS_WINDOWS else None
    if strip is not None and strip.native is not None:
        from System.Windows.Forms import Screen

        area = Screen.FromControl(strip.native).WorkingArea
        scale = ctypes.windll.user32.GetDpiForWindow(strip.native.Handle.ToInt32()) / 96 or 1
        return (round((area.Left + area.Width / 2) / scale - width / 2),
                round((area.Top + area.Height / 2) / scale - height / 2))
    return _position_centered(width, height)


def _box_vertical_resizer(box: list, size: list, grow_upward: bool, *, center=False) -> Callable[[float], None]:
    """사용량 팝업의 투명도 스트립 토글(usage.html 참고) 전용으로, 세로
    높이만 조절하는 함수다. _box_resizer의 드래그 손잡이용 리사이즈와는
    다르다: 모서리를 손으로 드래그해서 늘릴 때는 사용자가 드래그하는
    방향을 그대로 눈으로 따라가야 자연스럽다(그래서 기본값인
    FixPoint.NORTH|WEST를 쓴다 -- 왼쪽 위 모서리는 그대로 두고 크기만
    늘어남). 하지만 투명도 스트립이 열리고 닫히는 건 사람이 드래그하는 게
    아니라 자동으로 일어나는 리사이즈라서 따라갈 커서 자체가 없고, 여기서
    아무 생각 없이 기본값대로 아래로만 늘리면, _position_near_tray가
    창의 아래쪽 경계를 작업표시줄에 딱 붙여서 앵커해둔 경우 그대로
    작업표시줄을 침범하게 된다. 그래서 이럴 땐 FixPoint.SOUTH를 써서,
    아래쪽 경계(그리고 작업표시줄 옆에 붙여둔 그 앵커 위치)는 그대로
    고정하고 위쪽 경계를 움직이는 방식으로 늘리고 줄인다. `grow_upward`
    값은 팝업이 처음 만들어질 때, 그 창이 실제로 어느 쪽 경계에
    앵커됐는지를 보고 딱 한 번만 정해지고, 그 팝업이 살아있는 동안 계속
    고정된 값으로 쓰인다 -- 스트립을 열 때와 닫을 때 서로 다른
    fix_point를 쓰면, 창이 원래 있던 자리에서 슬쩍 어긋나 버리기
    때문이다."""
    fix_point = (FixPoint.SOUTH | FixPoint.WEST) if grow_upward else (FixPoint.NORTH | FixPoint.WEST)

    def _resize(dh: float) -> None:
        if not box:
            return
        size[1] = max(_MIN_POPUP_SIZE[1], size[1] + dh)
        try:
            box[0].resize(int(size[0]), int(size[1]), fix_point=fix_point)
            if center:
                box[0].move(*_login_position(*size))
        except Exception:
            pass

    return _resize


def _box_opacity_setter(box: list) -> Callable[[int], None]:
    """나중에 box 리스트에 담기게 될 창에, _apply_window_opacity를 통해
    투명도 퍼센트 값을 적용해주는 함수를 만들어서 돌려준다. _box_closer/
    _box_resizer와 똑같은 "리스트를 감싼 클로저" 패턴이라서, js_api가
    창을 직접 들고 있는 일이 없다."""

    def _apply(percent: int) -> None:
        if box:
            _apply_window_opacity(box[0], percent)

    return _apply


def limit_label(limit: LimitInfo, lang: str) -> str:
    """한도 하나의 화면 표시 이름. 처음 보는 종류(kind)도 숨기지 않고
    "기타 한도"로 보여준다 -- Anthropic이 새 한도를 추가했을 때, 이름은
    덜 친절해도 퍼센트/리셋 시각은 바로 보이는 게 아예 안 보이는 것보다
    낫다."""
    if limit.kind == "session":
        return i18n.t("limit.session", lang)
    if limit.kind == "weekly_all":
        return i18n.t("limit.weekly_all", lang)
    if limit.model:
        return i18n.t("limit.weekly_scoped", lang, model=limit.model)
    return i18n.t("limit.other", lang)


def _ms(value: Optional[datetime]) -> Optional[int]:
    return int(value.timestamp() * 1000) if value else None


def _outlook_to_dict(outlook: Outlook) -> dict:
    return {
        "state": outlook.state,
        "percent": outlook.percent,
        "projected": outlook.projected,
        "reach_at": _ms(outlook.reach_at),
        "resets_at": _ms(outlook.resets_at),
        "blocked_minutes": int(outlook.blocked.total_seconds() // 60) if outlook.blocked else None,
    }


def _history_to_dict(history_error: Optional[str]) -> dict:
    """사용량 팝업의 "예상" 칸과 하루별 막대에 쓸 값. 기록을 읽지 못했거나
    마지막 저장이 실패했으면 history_failed를 켜서, 화면이 "아직 기록이
    없음"과 "기록에 문제가 있음"을 구분해 보여 줄 수 있게 한다."""
    try:
        history = UsageHistory(usage_history_path())
        session = history.outlook("session")
        weekly = history.outlook("weekly_all")
        sessions_left = history.sessions_left()
        daily = history.daily_usage("weekly_all")
    except Exception:
        return {"history_failed": True, "outlook": None, "sessions_left": None, "daily": []}
    return {
        "history_failed": history_error is not None,
        "outlook": {"session": _outlook_to_dict(session), "weekly": _outlook_to_dict(weekly)},
        "sessions_left": sessions_left,
        "daily": [{"date": day.isoformat(), "value": value} for day, value in daily],
    }


def _usage_to_dict(usage: UsageData, lang: str, history: Optional[dict] = None) -> dict:
    """리셋 시각은 미리 문구로 만들지 않고 시각(epoch 밀리초) 그대로
    넘긴다 -- usage.html이 이걸로 "남은 시간"을 1분마다 다시 계산한다
    (reset_status_text 설명 참고).

    history(_history_to_dict)가 None이면 넣지 않는다. 화면은 이때 이전에 받은
    예측·막대를 그대로 둔다(수동 새로고침의 반환값이 그런 경우다 -- 그 직전에
    main이 push_usage_update로 기록까지 담아 이미 보내 준다)."""
    data = {
        "service": runtime.service,
        "limits": [
            {
                "kind": limit.kind,
                "label": limit_label(limit, lang),
                "percent": limit.percent,
                "reset_at": int(limit.resets_at.timestamp() * 1000) if limit.resets_at else None,
            }
            for limit in usage.limits
        ],
        "fetched_at": int(usage.fetched_at.timestamp() * 1000),
    }
    if history is not None:
        data["history"] = history
    return data


# 사용량 팝업은 한도 개수만큼 줄을 쌓아서 그리기 때문에, 창을 처음 만들
# 때의 높이도 그 개수에 맞춰 짐작한다. 이 값들은 usage.html을 Playwright로
# 그려서 잰 값이다(헤더 + 줄 하나의 높이 + 줄 사이 간격). 다만 실제 창은 화면
# 배율(DPI)에 따라 몇 px씩 어긋나게 뜰 수 있어서, 최종 높이는 창이 뜬 뒤
# usage.html의 fitWindowToContent()가 실제 내용 높이를 재서 맞춘다 -- 여기
# 값은 "처음 뜰 때 크게 움찔거리지 않을 만큼 가까운 출발점"이면 충분하다.
# 세션·주간(전체)은 원형 게이지 두 개로 한 줄에 그리고, 나머지 한도(모델 전용
# 주간 등)만 막대 줄로 쌓는다. BASE는 헤더 + 게이지 카드 + "예상" 카드 + 하루별
# 막대 카드 + 아래 줄, ROW는 모델별 한도 카드 안의 줄 하나다(2026-12-10 카드
# 구성으로 바꾸며 다시 잼: 모델별 한도 0개 394, 1개 479, 2개 549. 2026-12-13
# "예상" 카드를 늘 보이게 하며 그 카드 149 + 간격 10을 더함 -- 흔한 1개 구성에
# 딱 맞춘다). 기록을 못 읽어 "예상" 카드가 숨으면 fitWindowToContent()가 줄인다.
_USAGE_POPUP_RING_COUNT = 2
_USAGE_POPUP_BASE_HEIGHT = 568
_USAGE_POPUP_ROW_HEIGHT = 70


def _usage_popup_height(row_count: int) -> int:
    rows = max(row_count - _USAGE_POPUP_RING_COUNT, 0)
    return _USAGE_POPUP_BASE_HEIGHT + _USAGE_POPUP_ROW_HEIGHT * rows


class _UsageApi:
    """close_fn은 Window 객체 자체를 직접 참조하는 게 아니라 평범한
    클로저다 -- js_api 객체는 자신을 담고 있는 webview.Window를 다시
    가리키는 속성을 절대로 들고 있으면 안 된다. 그런 "서로를 참조하는
    고리"(창 -> js_api -> 다시 창)가 생기면, 실제 테스트에서
    WinForms/EdgeChromium 백엔드가 거의 매번 멈춰버리는 걸 확인했다:
    내부적으로 뭔가를 검사하는 과정(reflection)이 js_api의 속성들을 쭉
    훑다가 창을 다시 만나면, 거기서 끝없이 재귀 호출을 반복하게 된다
    (`window.native.AccessibilityObject.Bounds.Empty.Empty...`처럼
    계속 파고들다가, 결국 "최대 재귀 깊이 초과"로 GUI 스레드 전체가
    멈춰버리는 크래시였다). 반면 지역 변수 안에 담아둔 클로저는 이런
    단순한 "속성을 하나씩 따라가며 훑는" 방식으로는 아예 도달할 수가
    없어서, 이런 참조 고리 자체가 생기지 않는다."""

    def __init__(
        self,
        usage: Optional[UsageData],
        refresh_fn: Optional[Callable[[], Optional[UsageData]]],
        close_fn: Callable[[], None],
        resize_fn: Callable[[float, float], None],
        vertical_resize_fn: Callable[[float], None],
        opacity: int,
        opacity_fn: Callable[[int], None],
        lang: str,
        theme: str,
        refresh_failed: bool,
        glass: Optional[str] = None,
        history_error: Optional[str] = None,
        *,
        settings: Optional["_SettingsApi"] = None,
        account: Optional[AccountInfo] = None,
        logged_out: bool = False,
        on_switch: Optional[Callable[..., None]] = None,
        on_logout: Optional[Callable[[], Optional[UsageData]]] = None,
        screen: str = "usage",
        on_toggle_strip: Optional[Callable[[], bool]] = None,
    ):
        self._glass = glass
        self._history_error = history_error
        self._theme = theme
        self._refresh_failed = refresh_failed
        self._usage = usage
        self._refresh_fn = refresh_fn
        self._close_fn = close_fn
        self._resize_fn = resize_fn
        self._vertical_resize_fn = vertical_resize_fn
        self._opacity = opacity
        self._opacity_fn = opacity_fn
        self._lang = lang
        self._settings = settings
        self._account = account
        self._logged_out = logged_out
        self._on_switch = on_switch
        self._on_logout = on_logout
        self._screen = screen
        self._on_toggle_strip = on_toggle_strip

    def get_initial_data(self) -> dict:
        data = {
            "glass": self._glass,
            "opacity": self._opacity,
            "language": self._lang,
            "theme": self._theme,
            "refresh_failed": self._refresh_failed,
            "logged_out": self._logged_out,
            "dev": runtime.dev,
            "preview": runtime.preview,
            "multi_service": runtime.multi_service(),
            "service": runtime.service,
            "screen": self._screen,
            "version": __version__,
            # 계정 정보를 아직 못 가져왔으면 None -- 화면은 제목 아래 계정 줄을 숨긴다.
            "account": (
                {"email": self._account.email, "name": self._account.name, "organization": self._account.organization}
                if self._account else None
            ),
            "settings": self._settings.get_initial_data() if self._settings else None,
            # 머리줄의 "미니 모드" 버튼(미니 모드 띠 켜기·끄기). 띠가 없는 환경(macOS)이면 None이라 숨는다.
            "strip_visible": Config.load().strip_visible if self._on_toggle_strip else None,
        }
        # 로그아웃 상태나 시작 연결을 기다리는 중이면 보여 줄 사용량이 없다.
        if self._usage is not None and not self._logged_out:
            data.update(_usage_to_dict(self._usage, self._lang, _history_to_dict(self._history_error)))
        return data

    def save_settings(self, payload: dict) -> Optional[dict]:
        """설정 화면의 저장. 언어가 바뀌었으면 이 팝업의 언어도 바꾸고, 새 언어로
        만든 사용량을 돌려준다 -- 한도 이름은 Python이 번역해서 보내므로, 화면
        글자만 바꾸면 한도 이름만 예전 언어로 남아 한 화면에 두 언어가 섞인다."""
        global _usage_popup_lang
        if self._settings is None:
            return None
        self._settings.save(payload)
        new_lang = self._settings.language
        if new_lang == self._lang:
            return None
        self._lang = new_lang
        _usage_popup_lang = new_lang
        if self._usage is None or self._logged_out:
            return None
        return _usage_to_dict(self._usage, new_lang, _history_to_dict(self._history_error))

    def switch_account(self) -> None:
        """계정 변경(로그아웃 상태에서는 로그인). 저장된 세션을 지우고 로그인
        창을 띄운다 -- 화면이 메뉴 맨 위에 어느 계정인지 먼저 보여 주고, 메뉴를
        연 뒤에 한 번 더 눌러야 불리므로 실수로 한 번 눌러 바로 로그아웃되지 않는다."""
        if not runtime.multi_service() and self._on_switch is not None:
            self._on_switch()

    def connect_service(self, service: str, change_account: bool = False) -> None:
        if not runtime.multi_service() or self._on_switch is None:
            return
        if service not in ("claude", "codex") or type(change_account) is not bool:
            return
        if change_account and (self._logged_out or service != runtime.service):
            return
        self._on_switch(service, change_account)

    def open_releases(self) -> None:
        webbrowser.open(RELEASES_URL)

    def toggle_strip(self) -> Optional[bool]:
        """머리줄의 "미니 모드" 버튼. 바뀐 뒤 띠가 보이는지를 돌려준다."""
        if self._on_toggle_strip is None:
            return None
        return self._on_toggle_strip()

    def logout(self) -> Optional[str]:
        if self._on_logout is not None:
            usage = self._on_logout()
            if runtime.multi_service() and usage is not None:
                # 설정에서 언어를 바꿔도 로그아웃한 서비스 수치가 다시 나오지 않게 한다.
                self._usage = usage
        if runtime.multi_service():
            self._logged_out = runtime.service == "none"
            return runtime.service
        self._logged_out = True

    def refresh(self) -> Optional[dict]:
        if self._refresh_fn is None:
            return None
        new_usage = self._refresh_fn()
        if new_usage is None:
            return None
        self._usage = new_usage
        return _usage_to_dict(new_usage, self._lang)

    def close(self) -> None:
        self._close_fn()

    def resize_by(self, dw: float, dh: float) -> None:
        self._resize_fn(dw, dh)

    def resize_height_by(self, dh: float) -> None:
        """드래그 손잡이가 아니라 내용에 맞춰 창 높이를 맞출 때(usage.html의
        fitWindowToContent) 쓰는 함수다 -- 왜 이걸 별도 경로로 분리해야
        했는지는 _box_vertical_resizer 설명 참고."""
        self._vertical_resize_fn(dh)

    def preview_opacity(self, percent: int) -> None:
        """슬라이더를 드래그하는 동안 실시간으로 미리보기를 보여준다 --
        (_apply_window_opacity를 통해) 실제 창에 바로 적용은 되지만
        저장은 안 한다. 그래서 마우스를 떼기 전까지도 미리보기가 "실제로
        떼면 이렇게 보일 것"이라는 걸 정직하게 보여줄 수 있다."""
        try:
            self._opacity_fn(int(percent))
        except (TypeError, ValueError):
            pass

    def set_opacity(self, percent: int) -> None:
        """슬라이더에서 손을 뗐을 때 딱 한 번 호출된다 -- 최종 값을
        적용하고(혹시 이 호출 전에 preview_opacity가 한 번도 안 불렸을
        경우를 대비해서), 그 값을 저장해서 다음에 이 팝업을 다시 열어도
        기억하고 있게 한다."""
        try:
            percent = min(100, max(40, int(percent)))
        except (TypeError, ValueError):
            return
        self._opacity_fn(percent)

        def mutate(config: Config) -> None:
            config.usage_popup_opacity = percent

        Config.modify(mutate)


_singleton_windows: dict = {}
_shutting_down = False
# _singleton_windows 자체를 읽고 쓰는 걸 보호하는 락(아주 잠깐씩만 잠김)
# -- 아래 있는 "종류별 락"과는 다른 역할이다. 종류별 락은 (시간이 좀 걸릴
# 수도 있는) create() 호출 자체를 보호해서, 서로 관련 없는 팝업 종류끼리
# 서로를 기다리지 않게 해주는 것이다.
_singleton_dict_lock = threading.Lock()
_singleton_locks: dict = {}
_singleton_locks_meta_lock = threading.Lock()


def _lock_for(key: str) -> threading.Lock:
    """팝업 종류마다 각자 하나씩 락을 따로 쓴다 (전체가 락 하나를 같이
    쓰는 게 아니라) -- 안 그러면, 여는 데 시간이 좀 걸리는 팝업 하나를
    만드는 동안(예: WebView2/WinForms를 맨 처음 초기화할 때) 서로 아무
    관련 없는 다른 팝업(예: 설정 팝업)이 열리기 시작하는 것조차 막혀버릴
    수 있다 -- 두 클릭이 우연히 시간상 가깝게 일어났을 뿐인데도, 이
    둘은 원래 서로 독립적인 슬롯인데 말이다."""
    with _singleton_locks_meta_lock:
        if key not in _singleton_locks:
            _singleton_locks[key] = threading.Lock()
        return _singleton_locks[key]


def _focus_or_create(key: str, create: Callable[[], webview.Window], bring_existing: bool = True) -> None:
    """한 종류(`key`)의 팝업은 한 번에 최대 하나만 열려있게 보장한다.
    이게 없으면, 이미 열려있는 팝업을 트레이 아이콘(또는 메뉴 항목)을
    다시 클릭했을 때, 기존 창을 앞으로 가져오는 대신 겹쳐서 새 창이
    하나 더 떠버렸다.

    bring_existing=False는 미니 모드 띠용이다 -- 이미 떠 있으면 아무것도 하지 않는다
    (사용량이 갱신될 때마다 띠가 다른 앱의 포커스를 뺏으면 안 된다)."""
    lock = _lock_for(key)
    with lock:
        with _singleton_dict_lock:
            if key == "strip" and runtime.dev and ("usage" in _singleton_windows or _shutting_down):
                return
            existing = _singleton_windows.get(key)
        if existing is None:
            window = create()
            with _singleton_dict_lock:
                _singleton_windows[key] = window

            # 이 등록을 락을 놓기 전에(같은 with lock: 블록 안에서) 해두는
            # 이유: 만약 락을 놓은 뒤에 등록한다면, 그 짧은 틈에 창이 아주
            # 빠르게 닫혀버리는 극단적인 경우 이 핸들러가 아예 실행되지
            # 못해서, 이미 닫힌 창에 대한 죽은 참조가 _singleton_windows에
            # 영원히 남아있게 될 수 있다 -- 그러면 이 종류의 팝업은 앱을
            # 재시작하기 전까지 다시는 안 열리게 된다.
            def _unregister():
                with lock:
                    with _singleton_dict_lock:
                        if _singleton_windows.get(key) is not window:
                            return
                        del _singleton_windows[key]
                    if key == "usage" and runtime.dev and _IS_WINDOWS and not _shutting_down:
                        _set_strip_covered(False)

            window.events.closed += _unregister
            if key == "usage" and runtime.dev and _IS_WINDOWS:
                _set_strip_covered(True)
    if existing is not None and bring_existing:
        try:
            existing.show()
        except Exception:
            pass
        _bring_to_foreground(existing)


# 열려 있는 사용량 팝업을 열 때 정한 언어. 팝업의 나머지 글자(제목, 리셋 문구 등)는
# 다시 열어야 언어가 바뀌는데, 자동 갱신만 설정의 새 언어를 쓰면 한도 이름만 바뀌어
# 한 화면에 두 언어가 섞였다.
_usage_popup_lang = i18n.DEFAULT_LANGUAGE


def close_usage_popup() -> None:
    with _singleton_dict_lock:
        window = _singleton_windows.get("usage")
    if window is not None:
        _safe_destroy(window)


def push_usage_update(
    usage: UsageData, history_error: Optional[str] = None, *,
    login_complete: bool = False, account: Optional[AccountInfo] = None,
) -> None:
    """main.py가 백그라운드에서 사용량을 새로 가져오는 데 성공할 때마다
    호출한다. 이미 열려있는 사용량 팝업이 있으면 그 자리에서 바로 반영해서,
    사용자가 직접 새로고침 버튼을 눌러야만 최신 값이 보이는 상황을 막는다."""
    with _singleton_dict_lock:
        window = _singleton_windows.get("usage")
    if window is None:
        return
    lang = _usage_popup_lang
    payload = _usage_to_dict(usage, lang, _history_to_dict(history_error))
    if login_complete:
        payload["login_complete"] = True
        payload["account"] = (
            {"email": account.email, "name": account.name, "organization": account.organization}
            if account else None
        )
    data = json.dumps(payload)
    try:
        window.evaluate_js(f"window.__pushUsage && window.__pushUsage({data})")
        error_log.log_recovered("display_popup", channel="display")
    except Exception as exc:
        # 조회는 성공했는데 화면만 예전 값에 멈추는 경우라, 원인을 찾을 수 있게 남긴다.
        error_log.log_failure("display_popup", exc, channel="display")


def push_refresh_failed() -> None:
    """main.py가 백그라운드 갱신에 실패했을 때 호출한다. 예전에는 갱신에
    실패해도 열려 있는 팝업은 예전 숫자를 아무 표시 없이 그대로 보여줘서,
    그게 방금 받은 값인지 몇 시간 전 값인지 알 수가 없었다(실패 표시는 트레이
    툴팁에만 있었음). 팝업 아래쪽 "마지막 갱신" 줄을 빨간 "갱신 실패"로 바꾼다
    -- 다음에 갱신에 성공하면(push_usage_update) 원래대로 돌아온다."""
    with _singleton_dict_lock:
        window = _singleton_windows.get("usage")
    if window is None:
        return
    try:
        window.evaluate_js("window.__markRefreshFailed && window.__markRefreshFailed()")
    except Exception:
        pass


# ---- 미니 모드 띠 (Windows) ----
# 작업표시줄 바로 위에 늘 떠 있는 세션·주간 사용량 창(strip.html). 트레이
# 아이콘은 16px라 사용량이 잘 안 보여서, Windows에서는 트레이에 로고만 두고
# (tray_icon.build_logo_image) 사용량은 여기서 크게 보여 준다. macOS는 메뉴바
# 아이콘이 그대로 사용량을 보여 주고, 띠는 아직 확인하지 않아서 만들지 않는다.

# strip.html 내용(이름·숫자 / 막대 / 남은 시간, 49px) + 위아래 여백 10씩 + 테두리.
_STRIP_HEIGHT = 70
# 내용 폭을 재기 전의 처음 폭(짐작값). 뜬 뒤 strip.html이 fit_width로 맞춘다.
_STRIP_START_WIDTH = 270
_STRIP_MIN_WIDTH = 80
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_APPWINDOW = 0x00040000

# 띠에 보여 줄 마지막 상태. main.py가 update_strip으로 넣고, 새로 뜬 띠는
# get_initial_data로 가져간다(창이 뜨기 전에 온 갱신도 놓치지 않게).
_strip_state: dict = {"state": "connecting"}
_strip_on_click: Optional[Callable[[], None]] = None
_strip_on_close: Optional[Callable[[], None]] = None


def _strip_window() -> Optional[webview.Window]:
    with _singleton_dict_lock:
        return _singleton_windows.get("strip")


def _strip_covered() -> bool:
    with _singleton_dict_lock:
        return runtime.dev and "usage" in _singleton_windows


def _set_strip_covered(covered: bool) -> None:
    # 창을 파괴하면 끌어 놓은 위치가 사라진다. SW_SHOWNA(8)는 포커스도 뺏지 않는다.
    with _lock_for("strip"):
        window = _strip_window()
        if window is not None and not getattr(window, "_uw_destroyed", False):
            if not covered and not Config.load().strip_visible:
                return
            if window.native is None:
                window.events.shown.wait(5)
            if window.native is not None:
                ctypes.windll.user32.ShowWindow(window.native.Handle.ToInt32(), 0 if covered else 8)
    if not covered and _strip_on_click is not None:
        _render_strip()


class _StripApi:
    """띠 화면이 부르는 js_api. 창을 직접 들고 있지 않고 그때그때 찾는다
    (js_api가 창을 들고 있으면 안 되는 이유는 _UsageApi 설명 참고)."""

    def get_initial_data(self) -> dict:
        config = Config.load()
        return {
            "state": _strip_state,
            "theme": config.theme if config.theme in THEMES else DEFAULT_THEME,
            "glass": _glass_mode(),
            "opacity": config.usage_popup_opacity,
        }

    def open_popup(self) -> None:
        if _strip_on_click is not None:
            threading.Thread(target=_strip_on_click, daemon=True).start()

    def close_strip(self) -> None:
        """띠의 × 버튼. 창을 닫는 것뿐 아니라 "띠 끔"으로 저장하고 트레이 아이콘을
        사용량 표시로 되돌려야 해서, main.py가 넘긴 함수에 맡긴다."""
        if _strip_on_close is not None:
            threading.Thread(target=_strip_on_close, daemon=True).start()

    def fit_width(self, width: float) -> None:
        # WinForms의 resize는 숨긴 창도 다시 보이게 한다. 주기적인 폭 조절과 숨김을 직렬화한다.
        with _lock_for("strip"):
            if not _strip_covered():
                self._resize(width)

    def _resize(self, width: float) -> None:
        window = _strip_window()
        if window is None:
            return
        try:
            # 오른쪽 끝을 고정한다 -- 기본 자리가 트레이 바로 위(오른쪽 정렬)라서,
            # 숫자 자릿수가 바뀌어도 띠가 트레이 쪽에서 떨어지지 않는다.
            window.resize(
                max(_STRIP_MIN_WIDTH, int(width)), _STRIP_HEIGHT, fix_point=FixPoint.NORTH | FixPoint.EAST
            )
        except Exception:
            pass


def _hide_from_taskbar(window: webview.Window) -> None:
    """띠는 늘 떠 있는 보조 창이라 작업표시줄 버튼·Alt+Tab 목록에 나오면 안 된다.
    도구 창(WS_EX_TOOLWINDOW)으로 바꾸면 둘 다에서 빠진다."""

    def apply(*_args):
        try:
            hwnd = window.native.Handle.ToInt32()
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, (style | _WS_EX_TOOLWINDOW) & ~_WS_EX_APPWINDOW)
        except Exception:
            pass

    window.events.shown += apply


_WS_EX_TOPMOST = 0x00000008
# 그냥 -1로 넘기면 ctypes가 32비트 정수로 보내 64비트 Windows에서 "잘못된 창 핸들"(오류 1400)로
# 실패한다. 포인터 크기로 넘겨야 HWND_TOPMOST로 읽힌다.
_HWND_TOPMOST = ctypes.c_void_p(-1)
# 위치·크기·포커스는 그대로 두고 쌓는 순서만 바꾼다(NOSIZE | NOMOVE | NOACTIVATE).
# ASYNCWINDOWPOS는 띠 창 스레드가 바쁠 때 갱신 스레드가 기다리지 않게 한다.
_SWP_RESTORE_TOPMOST = 0x0001 | 0x0002 | 0x0010 | 0x4000


def _restore_strip_topmost(window: webview.Window) -> None:
    """띠의 '항상 위'가 꺼져 있으면 다시 건다. 2026-12-13에 이 표시가 빠져 띠가 다른 창
    뒤로 숨은 적이 있는데, 앱과 pywebview에는 끄는 코드가 없어 다른 프로그램 쪽으로
    보고 있다(원인 미확정). 켜져 있을 때는 건드리지 않는다 -- 매번 다시 걸면 띠와
    겹친 사용량 팝업 위로 띠가 갱신마다 튀어 올라온다."""
    try:
        hwnd = window.native.Handle.ToInt32()
        user32 = ctypes.windll.user32
        if not user32.GetWindowLongW(hwnd, _GWL_EXSTYLE) & _WS_EX_TOPMOST:
            user32.SetWindowPos(hwnd, _HWND_TOPMOST, 0, 0, 0, 0, _SWP_RESTORE_TOPMOST)
    except Exception:
        pass


def _sync_service_titles(service: str, lang: str) -> None:
    # 서비스 전환·언어 변경 때 이미 열려 있는 창은 다시 생성되지 않는다.
    title = i18n.service_title(service, lang)
    with _singleton_dict_lock:
        windows = [_singleton_windows.get(key) for key in ("strip", "usage")]
    for window in windows:
        if window is not None and window.title != title:
            try:
                window.set_title(title)
            except webview.errors.WebViewException:
                # 제목 변경 직전에 닫힌 창은 다음에 열 때 새 제목을 받는다.
                continue


def _create_strip() -> webview.Window:
    # 끌어서 옮긴 자리는 띠가 떠 있는 동안만 쓰고 저장하지 않는다. 끄고 다시 켜거나 앱을
    # 다시 시작하면 늘 트레이 바로 위 기본 자리에 뜬다(2026-12-14 사용자 요청: 옮기는 건
    # 잠깐 비키려는 것이고, 다시 켜면 원래 자리여야 한다).
    x, y, _grow_upward = _position_near_tray(_STRIP_START_WIDTH, _STRIP_HEIGHT)
    position = (x, y)
    window = _new_window(
        i18n.service_title(_strip_state.get("service", "none"), _strip_state.get("language", i18n.DEFAULT_LANGUAGE))
        if runtime.multi_service() else "Claude Usage",
        "strip.html", _StripApi(), _STRIP_START_WIDTH, _STRIP_HEIGHT, position,
        glass=_glass_mode(), focus=False, min_size=(_STRIP_MIN_WIDTH, _STRIP_HEIGHT),
    )
    _hide_from_taskbar(window)
    return window


def update_strip(state: dict, on_click: Callable[[], None], on_close: Callable[[], None]) -> None:
    """main.py가 사용량·로그인 상태가 바뀔 때마다(트레이 아이콘을 다시 그릴 때) 부른다.
    state는 {"state": "usage"|"connecting"|"logged_out", "session", "week",
    "failed", "language"}. 띠를 꺼 뒀으면 상태만 기억해 둔다. on_click은 띠를
    눌렀을 때, on_close는 띠의 × 버튼을 눌렀을 때 불린다."""
    global _strip_state, _strip_on_click, _strip_on_close
    if runtime.multi_service():
        _sync_service_titles(state.get("service", "none"), state["language"])
    if not _IS_WINDOWS:
        return
    _strip_state = state
    _strip_on_click = on_click
    _strip_on_close = on_close
    _render_strip()


def _render_strip() -> None:
    if _strip_covered() or not Config.load().strip_visible:
        return
    window = _strip_window()
    if window is None:
        # 새 창은 뜨면서 get_initial_data로 방금 넣은 상태를 가져간다.
        _focus_or_create("strip", _create_strip, bring_existing=False)
        return
    data = json.dumps(_strip_state)
    try:
        window.evaluate_js(f"window.__pushStrip && window.__pushStrip({data})")
        error_log.log_recovered("display_strip", channel="display")
    except Exception as exc:
        error_log.log_failure("display_strip", exc, channel="display")
    _restore_strip_topmost(window)


def hide_strip() -> None:
    window = _strip_window()
    if window is not None:
        _safe_destroy(window)


# 설정 화면·로그인 안내 화면으로 열 때의 처음 높이(짐작값). 실제 높이는 창이 뜬 뒤
# usage.html의 fitWindowToContent()가 맞춘다.
_USAGE_POPUP_OTHER_SCREEN_HEIGHT = 480


def show_usage_popup(
    usage: Optional[UsageData],
    on_refresh: Optional[Callable[[], Optional[UsageData]]] = None,
    refresh_failed: bool = False,
    history_error: Optional[str] = None,
    *,
    logged_out: bool = False,
    account: Optional[AccountInfo] = None,
    on_switch: Optional[Callable[..., None]] = None,
    on_logout: Optional[Callable[[], Optional[UsageData]]] = None,
    on_saved: Optional[Callable[[], None]] = None,
    screen: str = "usage",
    on_toggle_strip: Optional[Callable[[], bool]] = None,
) -> None:
    """사용량 팝업을 연다. 설정과 계정도 이 팝업 안에 있다(설정은 아래 줄 톱니로
    바꾸는 화면, 계정은 제목 아래 이메일 메뉴). screen="settings"면 설정 화면으로
    연다(트레이 메뉴 "설정"). 이미 열려 있으면 그 창을 앞으로 가져오고, 설정으로
    열라고 했으면 화면만 바꾼다.

    usage가 None이거나 logged_out이면 사용량 대신 로그인 안내(또는 연결 대기)
    화면을 보여 준다.

    on_refresh는 있는 경우, 새로고침 버튼을 눌렀을 때 인자 없이 호출되며
    새 데이터가 준비될 때까지 그 안에서 멈춰 있어도(block) 된다. 새로운
    UsageData를 반환하거나(실패 시 None) -- 여기서 멈춰 있어도 괜찮은 이유는
    pywebview가 js_api 호출을 자기 UI 스레드가 아닌 별도 스레드에서
    실행해주기 때문이다. on_saved는 설정을 저장한 직후 불린다. on_toggle_strip은
    머리줄의 "미니 모드" 버튼이 부르며, 바뀐 뒤 미니 모드 띠가 보이는지를 돌려준다."""
    with _singleton_dict_lock:
        existing = _singleton_windows.get("usage")
    if existing is not None and screen == "settings":
        try:
            existing.evaluate_js("window.__showScreen && window.__showScreen('settings')")
        except Exception:
            pass

    def create() -> webview.Window:
        global _usage_popup_lang
        box: list = []
        # 높이는 한도 개수(보통 2~3개)에 맞춰 짐작한다. 처음 높이일 뿐이고,
        # 창이 뜬 뒤 usage.html이 실제 내용 높이에 맞춘다.
        if usage is not None and not logged_out and screen == "usage":
            height = _usage_popup_height(len(usage.limits))
        else:
            height = _USAGE_POPUP_OTHER_SCREEN_HEIGHT
        width = 360
        size = [width, height]
        config = Config.load()
        opacity = config.usage_popup_opacity
        lang = config.language
        _usage_popup_lang = lang
        glass = _glass_mode()
        # 유리 창의 투명도는 창 전체를 흐리게 하는 대신 CSS 바탕의 진하기로
        # 낸다(usage.html). 창 전체 투명도(WS_EX_LAYERED)를 걸면 아크릴 흐림이
        # 꺼지기 때문이다(직접 시험해서 확인함).
        opacity_fn = (lambda percent: None) if glass else _box_opacity_setter(box)
        center = runtime.multi_service() and logged_out and screen == "usage"
        if center:
            x, y = _login_position(width, height)
            grow_upward = False
        else:
            x, y, grow_upward = _position_near_tray(width, height)
        api = _UsageApi(
            usage,
            on_refresh,
            _box_closer(box),
            _box_resizer(box, size),
            _box_vertical_resizer(box, size, grow_upward, center=center),
            opacity,
            opacity_fn,
            lang,
            config.theme,
            refresh_failed,
            glass,
            history_error,
            settings=_SettingsApi(config, on_saved),
            account=account,
            logged_out=logged_out,
            on_switch=on_switch,
            on_logout=on_logout,
            screen=screen,
            on_toggle_strip=on_toggle_strip,
        )
        service = "none" if runtime.multi_service() and logged_out else runtime.service
        title = i18n.service_title(service, lang)
        window = _new_window(title, "usage.html", api, width, height, (x, y), glass)
        box.append(window)
        if not glass:
            _apply_initial_opacity(window, opacity)
        return window

    _focus_or_create("usage", create)


def _tray_style_previews() -> dict:
    """설정 창의 "트레이 아이콘" 드롭다운 옆에 붙는 작은 미리보기 그림들. "도넛
    게이지", "막대" 같은 이름만으로는 실제로 어떤 모양인지 알기 어려워서,
    실제 트레이 아이콘을 그리는 코드(build_icon_image)로 그대로 그려서 넘긴다
    -- 그래서 설정 창의 미리보기와 진짜 트레이 아이콘 모양이 항상 같다."""
    previews = {}
    for style in STYLES:
        buf = io.BytesIO()
        build_icon_image(62, 35, style=style).save(buf, "PNG")
        previews[style] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    return previews


class _SettingsApi:
    """설정 화면의 값 읽기·저장. 설정 화면은 사용량 팝업 안의 한 화면이라
    창을 따로 갖지 않고, _UsageApi가 이 객체에 넘겨 쓴다."""

    def __init__(self, config: Config, on_saved: Optional[Callable[[], None]]):
        self._config = config
        self._on_saved = on_saved

    def get_initial_data(self) -> dict:
        return {
            "refresh_seconds": self._config.refresh_seconds,
            # 저장된 값이 지금은 없어진 스타일(예: 예전의 "liquid")이면, 드롭다운에
            # 맞는 항목이 없어서 빈칸으로 보인다 -- 실제로 그려지고 있는
            # 기본 스타일을 대신 선택해서 보여준다.
            "tray_icon_style": self._config.tray_icon_style if self._config.tray_icon_style in STYLES else DEFAULT_STYLE,
            "style_labels": i18n.tray_style_labels(self._config.language),
            "style_previews": _tray_style_previews(),
            "show_autostart": _IS_WINDOWS,
            "autostart_enabled": autostart.is_enabled() if _IS_WINDOWS else False,
            "language": self._config.language,
            "language_options": i18n.LANGUAGE_NAMES,
            "theme": self._config.theme if self._config.theme in THEMES else DEFAULT_THEME,
            "reset_alert_enabled": self._config.reset_alert_enabled,
            # 투명도는 Windows에서만 동작한다(유리 창은 바탕 진하기, 아니면 창 전체 투명도).
            "show_opacity": _IS_WINDOWS,
            "opacity": self._config.usage_popup_opacity,
        }

    def save(self, payload: dict) -> None:
        # self._config는 이 설정 팝업을 처음 열었을 때 시점의 스냅샷이다.
        # 그 사이에 사용량 팝업에서 투명도를 바꿔서 저장했을 수도 있는데,
        # 여기서 그 스냅샷을 그대로 통째로 저장해버리면 그 변경사항을
        # 조용히 덮어써서 없애버리게 된다(코드 점검 중 발견한, 실제로
        # 일어날 수 있는 값 유실 버그). 그래서 저장 직전에 파일에서 최신
        # 값을 다시 읽어와서, 이 팝업이 담당하는 필드만 바꾸고 나머지는
        # 그대로 둔다. Config.modify()가 이 읽기~저장 전체를 락으로 묶어서,
        # 바로 그 순간에 투명도 저장이 겹쳐도 어느 한쪽 값이 사라지지 않는다.
        def mutate(config: Config) -> None:
            try:
                # 상한 1일: 너무 큰 값(약 49.7일 초과)은 main.py 갱신 루프의 대기에서
                # 오류가 나 조용히 60초 주기로 돌았다. 설정 화면(usage.html)은 목록의 값만 보낸다.
                config.refresh_seconds = min(86400, max(5, int(payload.get("refresh_seconds", config.refresh_seconds))))
            except (TypeError, ValueError):
                pass
            config.tray_icon_style = payload.get("tray_icon_style") or DEFAULT_STYLE
            language = payload.get("language")
            if language in i18n.LANGUAGE_NAMES:
                config.language = language
            theme = payload.get("theme")
            if theme in THEMES:
                config.theme = theme
            if isinstance(payload.get("reset_alert_enabled"), bool):
                config.reset_alert_enabled = payload["reset_alert_enabled"]

        self._config = Config.modify(mutate)
        _push_theme_to_open_popups(self._config.theme)
        # 설정 화면은 값이 바뀔 때마다 바로 저장하는데(usage.html), 자동 실행 값이
        # 함께 오지 않은 저장(예: 자동 실행 줄이 안 보이는 환경)에서는 레지스트리를
        # 건드리지 않는다 -- "값이 없음"을 "끄기"로 받아들이면 안 되기 때문이다.
        if _IS_WINDOWS and "autostart" in payload:
            if payload["autostart"]:
                autostart.enable()
            else:
                autostart.disable()
        if self._on_saved is not None:
            self._on_saved()

    @property
    def language(self) -> str:
        return self._config.language


class _SplashApi:
    """스플래시 화면이 Python 쪽으로 다시 호출할 일은 어떤 언어로 보여줄지
    말고는 없다 -- 이 값은 창을 만드는 시점에 미리 받아서 갖고 있는다.
    이 창은 몇 초밖에 살지 않으므로, 다른 팝업들과 달리 도중에 Config를
    다시 확인할 필요가 없다."""

    def __init__(self, lang: str, glass: Optional[str], title: str):
        self._lang = lang
        self._glass = glass
        self._title = title

    def get_language(self) -> dict:
        config = Config.load()
        # 유리 진하기는 사용량 팝업과 같은 투명도 설정을 따른다(splash.html).
        return {"language": self._lang, "theme": config.theme, "glass": self._glass, "opacity": config.usage_popup_opacity,
                "service": runtime.service, "title": self._title}


def show_splash(lang: str) -> webview.Window:
    """시간이 걸릴 수 있는 로그인 확인과 첫 사용량 조회가 백그라운드 스레드에서
    끝나기도 전에, 시작하자마자 바로 보여준다 -- 이게 없으면 그 동안에는
    트레이 아이콘도 없고 화면에 뜬 창도 전혀 없어서, 앱이 조용히 실행에
    실패한 것처럼 보인다. 다시 열릴 일이 없으므로 싱글턴 창으로 등록하지
    않는다(_focus_or_create 참고) -- main.py가 필요한 참조를 직접 하나만
    들고 있다가, 시작 과정이 끝나면 스스로 닫는다."""
    width, height = 260, 220
    glass = _glass_mode()
    title = "AI Usage Widget"
    window = _new_window(
        title, "splash.html", _SplashApi(lang, glass, title), width, height,
        _position_centered(width, height), glass,
    )
    return window


def close_splash(window: webview.Window) -> None:
    _safe_destroy(window)
