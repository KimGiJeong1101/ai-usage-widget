"""프로그램의 진입점(entry point, 프로그램이 시작될 때 제일 먼저 실행되는
부분). 트레이 아이콘을 계속 띄워두고, 백그라운드에서 주기적으로 사용량을
갱신하고, 클릭하면 상세 정보/설정 팝업을 띄우는 역할을 전부 이 파일이
조율한다.

## 스레드(thread) 구조에 대해

pywebview는 webview.start()(메인 스레드에서 실행해야 함)를 부르기 전에
창이 하나라도 미리 만들어져 있어야만, 그 안에서 자기만의 이벤트 루프(계속
돌면서 화면을 그리고 입력을 받는 반복문)를 돌릴 수 있다. 반면 pystray(트레이
아이콘 라이브러리)는 자기만의 별도 백그라운드 스레드에서 돈다.

팝업을 여는 콜백(버튼을 눌렀을 때 실행되는 함수)들은 pystray의 콜백
안에서 webui.show_*_popup을 바로 부르지 않고, 항상 작은 데몬 스레드로
한 번 감싸서 실행한다. 이렇게 하는 이유: pystray의 Windows용 내부 구현은
메뉴 클릭 콜백을 아주 낮은 수준의 OS 메시지 루프 안에서 직접 호출하는데,
예전에 tkinter를 쓰던 시절엔 그 안에서 tkinter의 블로킹(작업이 끝날 때까지
멈춰서 기다리는) 호출을 하면 프로그램이 그대로 죽어버리는 문제가 있었다
(자세한 건 git 커밋 기록 참고). 지금 쓰는 pywebview의 창 생성은 테스트해본
바로는 같은 문제가 없었지만, 이렇게 스레드로 한 번 감싸는 데 드는 비용은
거의 없고 혹시 모를 위험을 확실히 없애주니 그대로 유지한다.
"""

import sys
import tempfile
import threading
import time
import webbrowser
from contextlib import nullcontext
from pathlib import Path
from typing import Callable, Optional

import pystray

from usage_widget import __version__, autostart, codex_fetcher, error_log, i18n, runtime, single_instance
from usage_widget.auth import LOGIN_TIMEOUT_SECONDS, has_saved_session, login_and_save_session
from usage_widget.config import DEFAULT_REFRESH_SECONDS, Config
from usage_widget.fetcher import SessionExpiredError, UsageData, browser_launch_lock, fetch_account_info, fetch_usage
from usage_widget.paths import session_state_path, usage_history_path
from usage_widget import self_update
from usage_widget.self_update import apply_update, can_self_update, cleanup_stale_update_files
from usage_widget.tray_icon import build_icon_image, build_logo_image
from usage_widget.update_check import RELEASES_URL, check_for_update
from usage_widget.usage_history import UsageHistory
from usage_widget.webui import (
    close_splash,
    close_usage_popup,
    hide_strip,
    init_gui,
    limit_label,
    push_refresh_failed,
    push_usage_update,
    reset_status_text,
    run_gui_loop,
    shutdown_gui,
    show_splash,
    show_usage_popup,
    update_strip,
)

# Windows는 사용량을 작업표시줄 위의 미니 모드 띠(webui.update_strip)로 보여 주고, 띠가
# 켜져 있는 동안은 트레이 아이콘에 앱 로고만 둔다. 띠를 끄면 트레이 아이콘이 다시
# 사용량을 그린다. macOS는 띠 없이 메뉴바 아이콘이 사용량을 보여 준다.
_IS_WINDOWS = sys.platform == "win32"

_UPDATE_CHECK_INTERVAL_SECONDS = 6 * 60 * 60

_update_available_version: Optional[str] = None
_update_notified_versions: set = set()
# 직전 자동 업데이트가 적용되지 않고 옛 버전이 다시 실행됐는지 -- 시작할 때
# cleanup_stale_update_files()가 알려주고, 트레이가 뜨면 알림으로 알린다.
_previous_update_failed = False

_latest_usage = None
_last_error = None
_account_info = None
_last_account_info_attempt = 0.0
_ACCOUNT_INFO_RETRY_SECONDS = 10 * 60
_logged_out = False  # 사용자가 명시적으로 "로그아웃"을 눌렀으면 True가 됨:
# 그 이후로는 "계정 변경"을 누르기 전까지, 사용량을 다시 가져오려는 시도도
# 자동 재로그인 시도도 완전히 멈춘 채로 있는다. 사용자가 재로그인 창을
# 그냥 닫아버린 경우와, 계정 전환이 진행 중인 동안에도 똑같이 True로 둔다.
# 시작할 때 첫 조회가 실패해서 스플래시 대신 트레이를 먼저 띄워 두고 다시
# 시도하는 동안 True. 이때는 보여줄 사용량(_latest_usage)이 아직 없다.
_startup_waiting = False

# _refresh_loop의 대기(sleep)를 중간에 깨우는 용도 -- 설정에서 갱신 주기를
# 바꿨을 때, 예전 주기만큼의 대기가 다 끝날 때까지 기다리지 않고 바로 새
# 주기가 반영되게 한다.
_refresh_wakeup = threading.Event()
# 이전 서비스의 조회가 끝나기 전에 다음 서비스로 넘어가면 결과와 기록이 섞인다.
_service_lock = threading.Lock()
_login_lock = threading.Lock()
_pending_login = None


def _service_guard():
    return _service_lock if runtime.multi_service() else nullcontext()
# 갱신 루프가 지금 기다리고 있는 주기 -- 설정 저장 시 주기가 실제로 바뀌었는지 비교용.
_current_refresh_interval = DEFAULT_REFRESH_SECONDS


class _LoginCancelledError(Exception):
    """재로그인 창이 떴는데 사용자가 로그인을 끝내지 않고 창을 닫아버렸을 때."""


def _tray_title(lang: str, service: Optional[str] = None) -> str:
    title = i18n.service_title(runtime.service if service is None else service, lang)
    if runtime.preview:
        return f"{i18n.t('tray.preview', lang)} {title}"
    return f"{i18n.t('tray.dev', lang)} {title}" if runtime.dev else title


def _update_icon(icon: pystray.Icon) -> None:
    """지금 사용량 퍼센트를 트레이 아이콘(Windows는 미니 모드 띠)에 반영한다. 만약 마지막으로
    시도한 갱신이 실패했거나 로그아웃 상태라면, 트레이 아이콘에 마우스를
    올렸을 때 뜨는 툴팁(tooltip)에 그 사실도 같이 적어준다 -- 이렇게 안
    하면, 백그라운드 스레드가 죽어버린 경우(예: 재로그인 창을 사용자가
    그냥 닫아버린 경우)에도 트레이 아이콘은 예전 데이터를 그대로 보여주고
    있을 텐데, 뭔가 잘못됐다는 걸 알려주는 표시가 전혀 없게 된다."""
    config = Config.load()
    lang = config.language
    service = "none" if runtime.multi_service() and _logged_out else runtime.service
    base = _tray_title(lang, service)
    if _logged_out:
        image = build_icon_image(0, 0, style=config.tray_icon_style, logged_out=True)
        icon.title = f"{base} ({i18n.t('tray.tooltip_logged_out', lang)})"
        strip = {"state": "logged_out"}
        if runtime.multi_service():
            strip["action"] = "relogin" if _last_error == "session.expired" else "login"
    elif _startup_waiting or (runtime.multi_service() and _latest_usage is None):
        image = build_icon_image(0, 0, style=config.tray_icon_style, logged_out=True)
        key = "tray.tooltip_connecting" if _startup_waiting else "connection.failed"
        icon.title = f"{base} ({i18n.t(key, lang)})"
        strip = {"state": "connecting" if _startup_waiting else "retry"}
    else:
        image = build_icon_image(_latest_usage.session_percent, _latest_usage.week_percent, style=config.tray_icon_style)
        usage_text = i18n.t(
            "tray.tooltip_usage", lang, session=_latest_usage.session_percent, week=_latest_usage.week_percent
        )
        label = f"{base} ({usage_text})"
        icon.title = label if _last_error is None else f"{label} ({i18n.t('tray.tooltip_error', lang)})"
        # 띠는 세션·주간 리셋까지 남은 시간도 보여 준다(화면이 이 시각으로 직접 세서 줄여 감).
        session_reset = next((l.resets_at for l in _latest_usage.limits if l.kind == "session"), None)
        week_reset = next((l.resets_at for l in _latest_usage.limits if l.kind == "weekly_all"), None)
        strip = {
            "state": "usage",
            "session": _latest_usage.session_percent,
            "week": _latest_usage.week_percent,
            "failed": _last_error is not None,
            "session_resets_at": int(session_reset.timestamp() * 1000) if session_reset else None,
            "week_resets_at": int(week_reset.timestamp() * 1000) if week_reset else None,
        }
    icon.icon = build_logo_image() if _IS_WINDOWS and config.strip_visible else image
    if runtime.multi_service() and service in ("claude", "codex"):
        strip["service"] = service
    pending = _pending_login
    if pending:
        target, cancel = pending
        strip = {"state": "login_pending", "service": target}
        icon.title = f"{_tray_title(lang, target)} · {i18n.t('login.cancel', lang)}"
    update_strip(
        {**strip, "language": lang},
        on_click=cancel.set if pending else lambda: _on_open(icon, None),
        on_close=lambda: _set_strip_visible(icon, False),
    )


# 한도마다 이 퍼센트를 처음 넘는 순간 트레이 알림을 한 번씩 띄운다.
_LIMIT_ALERT_THRESHOLDS = (80, 90)
# (서비스, 한도 종류, 모델) -> 마지막으로 알림을 띄운 단계(0/80/90). 리셋 시각은
# 키로 쓰지 않는다 -- API가 주는 리셋 시각은 요청할 때마다 마이크로초 단위로
# 조금씩 달라져서, 그걸 키로 쓰면 같은 한도가 매번 새 한도로 보여 알림이
# 반복될 수 있다.
_limit_alert_levels: dict = {}

# 이만큼 이상 썼던 한도가 리셋되면 알린다. 거의 안 쓴 채로 리셋되는 한도까지
# 알리면 5시간마다 알림이 떠서 귀찮기만 하다.
_RESET_ALERT_MIN_PERCENT = 80
# 퍼센트가 이만큼 이상 떨어지면 리셋으로 본다. 한 구간 안에서 사용량은 줄지
# 않지만, 반올림 등으로 1~2%p 흔들릴 가능성을 배제할 수 없어 여유를 둔다.
# 실제 리셋은 0% 근처로 떨어진다.
_RESET_DROP = 20
# (서비스, 한도 종류, 모델) -> 직전 갱신 때의 퍼센트. 계정이 바뀌면 비운다(다른
# 계정의 낮은 사용량을 리셋으로 착각하지 않게).
_last_limit_percents: dict = {}

# 마지막 기록 저장이 실패했으면 그 이유. 팝업이 예측·하루별 막대 자리에
# "기록 없음" 대신 "기록을 저장하지 못함"을 보여 줄 때 쓴다.
_history_error: Optional[str] = None


def _record_history(usage: UsageData) -> None:
    """받아 온 사용량을 기록에 쌓는다. 기록은 예측·그래프용 덤이라, 디스크
    문제 등으로 저장이 실패해도 사용량 갱신 자체는 계속돼야 한다. 대신 실패
    사실은 _history_error에 남겨 화면에서 구분할 수 있게 한다."""
    global _history_error
    try:
        UsageHistory(usage_history_path()).record(usage)
        _history_error = None
    except Exception as exc:
        _history_error = str(exc)


def _notify_relogin_needed(icon: pystray.Icon) -> None:
    """백그라운드 갱신 중 세션이 만료돼서 재로그인 창을 띄우기 직전에 알린다.
    자리를 비운 사이(주말 등) 뜬 로그인 창은 다른 창 뒤에 숨어 있기 쉬워서,
    위젯이 왜 멈춰 있는지 알 수 없었다. 이 창은 LOGIN_TIMEOUT_SECONDS가 지나면
    저절로 닫히고 위젯은 로그아웃(일시정지) 상태가 된다."""
    try:
        lang = Config.load().language
        icon.notify(
            i18n.t("notify.relogin_msg", lang, minutes=LOGIN_TIMEOUT_SECONDS // 60),
            i18n.t("notify.relogin_title", lang),
        )
    except Exception:
        pass


def _clear_account_alerts() -> None:
    # 서비스 전환만으로 같은 한도 알림이 반복되지 않도록 해당 계정의 상태만 비운다.
    if not runtime.multi_service():
        _last_limit_percents.clear()
        return
    for state in (_last_limit_percents, _limit_alert_levels):
        for key in list(state):
            if key[0] == runtime.service:
                del state[key]


def _alert_title(text: str, lang: str) -> str:
    return f"{_tray_title(lang)} · {text}" if runtime.multi_service() else text


def _notify_limit_thresholds(icon: pystray.Icon, usage: UsageData) -> None:
    """한도가 80%/90%를 새로 넘었으면 알림을 띄운다. 같은 단계에서는 한 번만
    알리고, 사용량이 다시 그 아래로 내려가면(= 리셋됨) 기록도 같이 내려서,
    다음에 또 넘으면 다시 알린다. 팝업을 열어보지 않아도 한도가 다 차기
    전에 미리 알 수 있게 하려는 것이다. 알림은 "되면 좋고 안 돼도 그만"이라
    여기서 나는 예외가 사용량 갱신 자체를 실패로 만들면 안 된다."""
    try:
        lang = Config.load().language
        for limit in usage.limits:
            key = (runtime.service, limit.kind, limit.model)
            level = max((t for t in _LIMIT_ALERT_THRESHOLDS if limit.percent >= t), default=0)
            previous = _limit_alert_levels.get(key, 0)
            _limit_alert_levels[key] = level
            if level > previous:
                icon.notify(
                    i18n.t(
                        "notify.limit_msg",
                        lang,
                        label=limit_label(limit, lang),
                        reset=reset_status_text(limit.resets_at, lang),
                    ),
                    _alert_title(i18n.t("notify.limit_title", lang, percent=limit.percent), lang),
                )
    except Exception:
        pass


def _notify_limit_resets(icon: pystray.Icon, usage: UsageData) -> None:
    """80% 이상 썼던 한도가 리셋됐으면 알린다. 한도에 막혀 기다리던 사람이
    팝업을 계속 열어 보지 않아도 다시 쓸 수 있게 된 걸 알 수 있게 하려는 것이다.
    _notify_limit_thresholds와 같은 이유로, 여기서 나는 예외는 삼킨다."""
    try:
        config = Config.load()
        lang = config.language
        for limit in usage.limits:
            key = (runtime.service, limit.kind, limit.model)
            previous = _last_limit_percents.get(key)
            _last_limit_percents[key] = limit.percent
            if (
                config.reset_alert_enabled
                and previous is not None
                and previous >= _RESET_ALERT_MIN_PERCENT
                and previous - limit.percent >= _RESET_DROP
            ):
                icon.notify(
                    i18n.t("notify.reset_msg", lang),
                    _alert_title(i18n.t("notify.reset_title", lang, label=limit_label(limit, lang)), lang),
                )
    except Exception:
        pass


def _fetch_with_relogin(before_login: Optional[Callable[[], None]] = None):
    """사용량을 가져오다가 로그인이 만료된 걸 발견하면 재로그인을 시도하고,
    그래도 안 되면 fetch_usage()가 던지는 예외를 그대로 다시 던진다 -- 이걸
    호출하는 쪽에서 이 예외를 알아서 잡아야 한다. 한 번 가져오다 실패한
    것(네트워크가 잠깐 끊기거나, 재로그인 창을 사용자가 그냥 닫거나,
    claude.ai가 API 형식을 바꾸는 등) 때문에 백그라운드 갱신 스레드가
    조용히 죽어버리거나 팝업이 먹통이 되면 안 되기 때문이다.

    사용자가 재로그인 창을 닫아버리면 _LoginCancelledError를 던진다 -- 이걸
    받은 쪽은 로그인 창을 또 띄우지 말고 일시정지(_logged_out) 상태로
    넘어가야 한다. 안 그러면 갱신 주기마다 Chrome 창이 계속 다시 뜬다.

    before_login은 있는 경우, 로그인 창을 실제로 띄우기 직전에 한 번
    불린다 (예: 시작할 때 떠 있는 스플래시가 로그인 창을 가리지 않게
    먼저 닫기)."""
    global _account_info
    try:
        if runtime.service == "codex":
            usage, _account_info = codex_fetcher.fetch()
            return usage
        return fetch_usage()
    except SessionExpiredError:
        if runtime.multi_service():
            # 만료 시 백그라운드에서 인증 창을 열지 않고 클릭을 기다린다.
            raise _LoginCancelledError("session.expired") from None
        if _logged_out:
            # 로그아웃(또는 계정 전환)이 진행되는 도중에 이 갱신이 겹친
            # 경우다 -- 사용자가 방금 스스로 로그아웃했는데 로그인 창이
            # 불쑥 뜨면 안 된다.
            raise
        if before_login is not None:
            before_login()
        if not login_and_save_session():
            raise _LoginCancelledError("login window closed before signing in")
        # 재로그인할 때 예전과 다른 계정으로 로그인했을 수도 있으니,
        # 계정 메뉴에 보여줄 이름/이메일/소속 조직도 같이 새로 가져온다.
        _refresh_account_info()
        return fetch_usage()


def _refresh_account_info() -> None:
    """되면 좋고 안 돼도 그만인 작업이다 -- 이름/이메일/소속 조직은 "계정"
    팝업에서만 보여주는 정보라서, 여기서 실패해도 사용량을 가져오는 것
    자체에는 전혀 영향을 주면 안 된다."""
    global _account_info, _last_account_info_attempt
    if runtime.service == "codex":
        return
    _last_account_info_attempt = time.monotonic()
    try:
        _account_info = fetch_account_info()
    except Exception:
        _account_info = None


def _retry_account_info_if_missing() -> None:
    """시작할 때 계정 정보 조회가 한 번 실패하면(네트워크가 잠깐 끊김 등),
    예전에는 다시 시도하는 곳이 없어서 계정 팝업에 "확인 중..."이 영원히
    떠 있었다. 사용량 조회에 성공한(= 세션은 멀쩡한) 시점에 계정 정보가
    아직 없으면 다시 시도하되, headless Chrome을 매 주기마다 한 번씩 더
    띄우는 일이 없도록 시도 간격을 둔다."""
    if _account_info is None and time.monotonic() - _last_account_info_attempt >= _ACCOUNT_INFO_RETRY_SECONDS:
        _refresh_account_info()


def _refresh_loop(icon: pystray.Icon) -> None:
    global _latest_usage, _last_error, _logged_out, _current_refresh_interval
    while True:
        try:
            config = Config.load()
            with _service_guard():
                if not _logged_out:
                    try:
                        _latest_usage = _fetch_with_relogin(before_login=lambda: _notify_relogin_needed(icon))
                        _last_error = None
                        error_log.log_recovered("refresh")
                        _record_history(_latest_usage)
                        push_usage_update(_latest_usage, _history_error)
                        _notify_limit_thresholds(icon, _latest_usage)
                        _notify_limit_resets(icon, _latest_usage)
                        _retry_account_info_if_missing()
                    except _LoginCancelledError as exc:
                        # 사용자가 재로그인 창을 닫았다 = 지금은 로그인할 생각이
                        # 없다는 뜻이다. 다음 주기에 또 로그인 창을 띄우지 않고,
                        # "로그아웃"을 눌렀을 때와 같은 일시정지 상태로 넘어간다
                        # (트레이 아이콘이 회색이 되고, 팝업의 로그인 안내 화면에서
                        # 다시 로그인할 수 있다).
                        _last_error = str(exc)
                        _logged_out = True
                        if runtime.multi_service():
                            close_usage_popup()
                    except Exception as exc:
                        _last_error = str(exc)
                        error_log.log_failure("refresh", exc)
                        # 열려 있는 사용량 팝업 아래쪽에도 "갱신 실패"를 띄운다 --
                        # 안 그러면 팝업만 봐서는 예전 숫자인 줄 모른다.
                        push_refresh_failed()
                    _update_icon(icon)
            interval = config.refresh_seconds
            if not isinstance(interval, (int, float)) or interval <= 0:
                interval = DEFAULT_REFRESH_SECONDS
            _current_refresh_interval = interval
            _refresh_wakeup.wait(interval)
            _refresh_wakeup.clear()
        except Exception:
            # config.json 안에 이 버전이 예상하지 못한 값이 들어있을 수도
            # 있다(예: 누가 직접 손으로 고치다가 refresh_seconds를 이상한
            # 값으로 만들어버린 경우). 이 반복문 안에서 일어나는 어떤
            # 예외든(time.sleep()에서 나는 예외도 포함) 잡지 않고 그냥
            # 두면, 이 데몬 스레드가 조용히 영원히 죽어버려서 트레이
            # 아이콘이 예전 데이터에 멈춰버리는데, 뭔가 잘못됐다는 표시가
            # 전혀 없게 된다 -- 이게 바로 _update_icon의 설명에서 경고하는
            # 바로 그 상황이다.
            time.sleep(DEFAULT_REFRESH_SECONDS)


def _manual_refresh(icon: pystray.Icon) -> Optional[UsageData]:
    """사용량을 새로 가져와서 돌려준다 (실패하면 None). 여기서 시간이 걸려도
    괜찮다: pywebview는 이런 js_api 호출을 화면을 그리는 스레드가 아니라
    이미 별도 스레드에서 처리해주기 때문에, 여기서 오래 걸려도 팝업 화면이
    멈추지 않는다.

    로그아웃 상태에서는 아무것도 안 하고 None을 돌려준다 -- 고정해둔 사용량
    팝업이 로그아웃 뒤에도 열려있을 수 있는데, 거기서 새로고침을 누른다고
    로그인 창이 뜨면 안 된다(다시 로그인하는 정식 경로는 팝업의 로그인 버튼이다)."""
    global _latest_usage, _last_error, _logged_out
    with _service_guard():
        if _logged_out:
            return None
        try:
            _latest_usage = _fetch_with_relogin()
            _last_error = None
            error_log.log_recovered("manual_refresh")
            _update_icon(icon)
            _record_history(_latest_usage)
            push_usage_update(_latest_usage, _history_error)
            _notify_limit_thresholds(icon, _latest_usage)
            _notify_limit_resets(icon, _latest_usage)
            return _latest_usage
        except _LoginCancelledError as exc:
            _last_error = str(exc)
            _logged_out = True
            if runtime.multi_service():
                close_usage_popup()
            _update_icon(icon)
            return None
        except Exception as exc:
            _last_error = str(exc)
            error_log.log_failure("manual_refresh", exc)
            _update_icon(icon)
            return None


def _do_logout(icon: pystray.Icon) -> Optional[UsageData]:
    """세션 파일을 지우기 전에 fetcher.py와 같은 락(browser_launch_lock)을
    먼저 잡는다 -- 안 그러면, 마침 백그라운드 스레드가 이 파일을 읽어서
    (storage_state로) Chrome 요청을 보내는 도중에 파일이 사라져버려서,
    "세션이 만료됐다"는 정상적인 에러 대신 알아보기 힘든 에러가 나는
    경우가 생길 수 있다. 이 락 덕분에 파일 삭제는 항상 진행 중이던
    요청이 끝난 뒤에만 일어난다.

    _logged_out은 파일을 지우기 *전에* 먼저 켠다 -- 순서가 반대면, 파일은
    이미 지워졌는데 플래그는 아직 False인 짧은 틈에 백그라운드 갱신이
    끼어들어서 "세션 없음 = 재로그인 필요"로 판단하고, 방금 로그아웃한
    사용자 앞에 로그인 창을 띄울 수 있다."""
    global _logged_out, _account_info, _latest_usage, _last_error
    with _service_guard():
        if runtime.multi_service():
            if _logged_out or _login_lock.locked():
                return
            other = "claude" if runtime.service == "codex" else "codex"
            if runtime.service == "codex":
                codex_fetcher.disconnect()
            else:
                with browser_launch_lock:
                    session_state_path().unlink(missing_ok=True)
            Config.modify(lambda config: setattr(config, "last_service", "none"))
            _latest_usage = None
            _last_error = None
        _logged_out = True
        _clear_account_alerts()
        if not runtime.multi_service():
            with browser_launch_lock:
                session_state_path().unlink(missing_ok=True)
        _account_info = None
        if runtime.multi_service():
            runtime.service = "none"
            saved = has_saved_session() if other == "claude" else codex_fetcher.has_saved_session()
            if saved:
                _connect_service(icon, other, allow_login=False)
                if not _logged_out:
                    return _latest_usage
        _update_icon(icon)


def _connection_error_key(exc):
    if isinstance(exc, SessionExpiredError):
        return "connection.expired"
    if isinstance(exc, TimeoutError) or (isinstance(exc, codex_fetcher.CodexError) and str(exc) == "codex.timeout"):
        return "connection.timeout"
    if isinstance(exc, codex_fetcher.CodexError) and str(exc) in ("codex.unavailable", "codex.incomplete"):
        return str(exc)
    return "connection.failed"


def _authenticate(icon, service, cancel):
    global _pending_login
    # 인증과 첫 조회가 모두 끝날 때까지 기존 파일을 건드리지 않는다.
    destination = codex_fetcher.auth_path() if service == "codex" else session_state_path()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix="login-") as folder:
        candidate = Path(folder) / destination.name
        _pending_login = (service, cancel)
        try:
            _update_icon(icon)
            icon.update_menu()
            if service == "codex":
                usage, account = codex_fetcher.fetch(allow_login=True, home=candidate.parent, cancel=cancel)
            else:
                if not login_and_save_session(session_path=candidate, cancel=cancel):
                    return None
                usage = fetch_usage(session_path=candidate)
                account = None
            if cancel.is_set():
                return None
            previous = Config.load().last_service
            Config.modify(lambda config: setattr(config, "last_service", service))
            try:
                candidate.replace(destination)
            except OSError:
                Config.modify(lambda config: setattr(config, "last_service", previous))
                raise
            return usage, account
        finally:
            _pending_login = None
            icon.update_menu()
            _update_icon(icon)


def _connect_service(icon: pystray.Icon, service: str, *, allow_login: bool = True, change_account=False) -> None:
    global _logged_out, _account_info, _latest_usage, _last_error
    lang = Config.load().language
    cancel = threading.Event()
    try:
        if not change_account:
            try:
                if service == "codex":
                    usage, account = codex_fetcher.fetch(allow_login=False, change_account=False)
                elif has_saved_session():
                    usage, account = fetch_usage(), None
                else:
                    raise SessionExpiredError()
            except SessionExpiredError:
                if not allow_login:
                    raise
                change_account = True
        if change_account:
            result = _authenticate(icon, service, cancel)
            if result is None:
                return
            usage, account = result
        else:
            Config.modify(lambda config: setattr(config, "last_service", service))
    except Exception as exc:
        if cancel.is_set() or isinstance(exc, codex_fetcher.LoginCancelled):
            return
        if isinstance(exc, SessionExpiredError) and _logged_out:
            _last_error = "session.expired"
            _update_icon(icon)
        key = _connection_error_key(exc)
        icon.notify(i18n.t(key, lang), _tray_title(lang, service))
        return

    if runtime.service == service:
        _clear_account_alerts()
    runtime.service = service
    _latest_usage, _account_info = usage, account
    _logged_out, _last_error = False, None
    _record_history(usage)
    _notify_limit_thresholds(icon, usage)
    _notify_limit_resets(icon, usage)
    _refresh_account_info()
    _update_icon(icon)
    push_usage_update(usage, _history_error, login_complete=True, account=_account_info)
    if allow_login:
        _open_popup(icon, "usage")


def _do_switch_account(icon: pystray.Icon, service: str = "claude", change_account=False) -> None:
    """다른 서비스의 세션은 유지하고 같은 서비스의 계정 변경은 다시 인증한다. 수동
    새로고침과 마찬가지로 별도의 작업용 스레드(worker thread)에서 실행한다
    -- login_and_save_session()은 사용자가 로그인을 끝내거나 창을 닫을
    때까지 계속 멈춰서 기다리는 함수인데, 이걸 그냥 메인 스레드에서
    부르면 그동안 pystray의 메시지 루프 전체가 멈춰버린다."""

    if service not in ("claude", "codex") or (service == "codex" and not runtime.multi_service()):
        return

    def worker():
        if runtime.multi_service() and not _login_lock.acquire(blocking=False):
            return
        try:
            with _service_guard():
                if runtime.multi_service():
                    if change_account and (_logged_out or service != runtime.service):
                        return
                    _connect_service(icon, service, change_account=change_account)
                else:
                    change_claude()
        finally:
            if runtime.multi_service():
                _login_lock.release()

    def change_claude():
        global _latest_usage, _last_error, _logged_out, _account_info
        # 계정 전환이 진행되는 동안에는 백그라운드 갱신 루프를 일시정지
        # 상태로 둔다 -- 안 그러면 세션 파일이 지워진 걸 본 갱신 루프도
        # "재로그인 필요"로 판단해서 자기 로그인 창을 띄우려고 락 뒤에서
        # 기다리게 되고, 사용자가 이 로그인 창을 닫자마자 그쪽 창이 또
        # 뜬다. 로그인에 성공했을 때만 아래에서 다시 False로 푼다.
        _logged_out = True
        _clear_account_alerts()
        # _do_logout과 같은 이유로, 삭제 자체도 락으로 감싼다(_do_logout의
        # 독스트링 참고).
        with browser_launch_lock:
            session_state_path().unlink(missing_ok=True)
        _account_info = None
        try:
            if not login_and_save_session():
                # 사용자가 로그인 창을 닫았다 -- 여기서 _fetch_with_relogin()
                # 같은 걸 부르면 "세션 없음"을 보고 로그인 창을 한 번 더
                # 띄우게 되니, 그냥 로그아웃(일시정지) 상태로 끝낸다.
                _update_icon(icon)
                return
            # 방금 로그인을 끝냈으니 재로그인 로직 없이 바로 가져온다.
            _latest_usage = fetch_usage()
            _last_error = None
            _logged_out = False
            _record_history(_latest_usage)
            push_usage_update(_latest_usage, _history_error)
            _refresh_account_info()
        except Exception as exc:
            _last_error = str(exc)
            _logged_out = True  # 로그인이 끝까지 안 됐으니 계속 일시정지 상태로 둔다(자꾸 재시도하며 귀찮게 하지 않음)
        _update_icon(icon)

    threading.Thread(target=worker, daemon=True).start()


def _notify_still_connecting(icon: pystray.Icon) -> None:
    """시작할 때 첫 조회를 다시 시도하는 동안 "열기"를 누르면 부른다. 보여줄
    사용량이 아직 없어서 창 대신 알림만 띄운다."""
    try:
        lang = Config.load().language
        icon.notify(i18n.t("notify.connecting_msg", lang), _tray_title(lang))
    except Exception:
        pass


def _settings_saved(icon: pystray.Icon) -> None:
    _update_icon(icon)
    # _update_icon은 아이콘 이미지/툴팁만 다시 그려준다 -- 메뉴 항목
    # 이름들(열기/설정/종료. 지금은 전부 언어에 따라 값이 바뀌는
    # 함수 형태다)은 다음에 뭔가 다른 이유로 update_menu()가 불릴 때까지
    # (예: 6시간마다 도는 업데이트 확인 루프) 다시 그려지지 않는다.
    # 그래서 icon.update_menu()를 여기서 직접 한 번 더 불러줘야, 설정에서
    # 언어를 바꿨을 때 "안 바뀐 것처럼 보이는" 문제가 안 생긴다.
    icon.update_menu()
    # 갱신 주기를 바꿨다면, 예전 주기로 걸어둔 대기가 끝날 때까지
    # 기다리지 않고 바로 새 주기로 다시 시작하게 한다(예: 3600초에서
    # 60초로 바꿨는데 최대 1시간 동안 반영이 안 되는 문제). 설정은 값이
    # 바뀔 때마다 바로 저장하므로, 갱신 주기가 실제로 바뀐 경우에만 깨운다
    # -- 안 그러면 테마/언어를 바꿀 때마다 사용량 조회가 한 번씩 더 돈다.
    if Config.load().refresh_seconds != _current_refresh_interval:
        _refresh_wakeup.set()


def _open_popup(icon: pystray.Icon, screen: str) -> None:
    """사용량 팝업을 연다. 설정·계정도 이 팝업 안에 있다. 로그아웃 상태면
    사용량 대신 로그인 안내 화면이 보이고, 시작 연결을 기다리는 중(사용량
    없음)이면 연결 대기 화면이 보인다.

    시작 연결을 기다리는 동안에는 계정을 넘기지 않는다 -- 이때 계정 전환·
    로그아웃이 끼어들면 시작 재시도가 세션 없음으로 실패해 앱이 꺼진다."""
    threading.Thread(
        target=lambda: show_usage_popup(
            _latest_usage,
            on_refresh=lambda: _manual_refresh(icon),
            refresh_failed=_last_error is not None,
            history_error=_history_error,
            logged_out=_logged_out,
            account=None if _startup_waiting else _account_info,
            on_switch=None if _startup_waiting else (
                lambda service="claude", change=False: _do_switch_account(icon, service, change)
            ),
            on_logout=None if _startup_waiting else (lambda: _do_logout(icon)),
            on_saved=lambda: _settings_saved(icon),
            screen=screen,
            on_toggle_strip=(lambda: _set_strip_visible(icon)) if _IS_WINDOWS else None,
        ),
        daemon=True,
    ).start()


def _on_open(icon: pystray.Icon, item) -> None:
    if runtime.multi_service() and _login_lock.locked():
        lang = Config.load().language
        pending = codex_fetcher.login_pending.is_set()
        key = "codex.connecting" if pending else "tray.tooltip_connecting"
        icon.notify(i18n.t(key, lang), _tray_title(lang, "codex" if pending else "none"))
        return
    if _startup_waiting:
        _notify_still_connecting(icon)
        return
    if runtime.multi_service() and not _logged_out and _latest_usage is None and _last_error:
        _do_switch_account(icon, runtime.service)
        return
    _open_popup(icon, "usage")


def _on_settings(icon: pystray.Icon, item) -> None:
    if runtime.multi_service() and _login_lock.locked():
        _on_open(icon, item)
        return
    _open_popup(icon, "settings")


def _set_strip_visible(icon: pystray.Icon, visible: Optional[bool] = None) -> bool:
    """미니 모드 띠를 켜거나 끄고 저장한다(visible이 None이면 뒤집는다). 띠의 × 버튼,
    사용량 팝업의 "미니 모드" 버튼, 트레이 메뉴가 모두 여기를 거친다. 바뀐 뒤 띠가
    보이는지를 돌려준다."""

    def mutate(config: Config) -> None:
        config.strip_visible = (not config.strip_visible) if visible is None else visible

    shown = Config.modify(mutate).strip_visible
    if not shown:
        hide_strip()
    # 트레이 아이콘을 로고/사용량 중 맞는 쪽으로 다시 그리고, 켰으면 띠를 띄운다.
    _update_icon(icon)
    icon.update_menu()  # 메뉴의 체크 표시를 다시 그린다(_settings_saved와 같은 이유)
    return shown


def _on_toggle_strip(icon: pystray.Icon, item) -> None:
    """트레이 메뉴의 "미니 모드". 띠 창을 만들고 없애는 일은 pystray 콜백
    밖(데몬 스레드)에서 한다 -- 이 파일 맨 위 설명과 같은 이유."""
    threading.Thread(target=lambda: _set_strip_visible(icon), daemon=True).start()


def _on_quit(icon: pystray.Icon, item) -> None:
    _cancel_login(icon, item)
    icon.stop()
    shutdown_gui()


_update_in_progress = False
_update_checking = False


def _update_menu_text(item) -> str:
    """이 메뉴 항목은 "새 버전이 있다는 걸 알게 됐을 때만" 나타나는 게
    아니라, 항상 보이게 만들었다. 그래야 지금 실행 중인 버전이 몇인지
    확인할 수 있는 고정된 자리가 생기고, 언제든 원할 때 바로 확인해볼 수
    있다 -- 백그라운드 확인 타이밍에 따라 메뉴 항목이 있다가 없다가 하는
    것보다 훨씬 예측 가능하다."""
    lang = Config.load().language
    if _update_in_progress:
        return i18n.t("update.applying", lang)
    if _update_checking:
        return i18n.t("update.checking", lang)
    if _update_available_version is not None:
        label = i18n.t("update.action_now", lang) if can_self_update() else i18n.t("update.action_download", lang)
        return i18n.t("update.new_version", lang, version=_update_available_version, label=label)
    return i18n.t("update.current_version", lang, version=__version__)


def _update_menu_enabled(item) -> bool:
    return not _update_in_progress and not _update_checking


def _update_cause_text(exc: BaseException, lang: str) -> str:
    """업데이트 실패 알림에 넣을 원인 안내. 인증서·프록시·백신처럼 원인을 가른
    경우엔 할 일을 알려 주는 문구를, 가르지 못하면 원래 오류 문구를 보여준다."""
    cause = self_update.classify_error(exc)
    if cause != "other":
        return i18n.t(f"update.cause.{cause}", lang)
    # self_update.py는 이 두 가지 경우에 대해 사람이 읽을 문장이 아니라 고정된
    # 영어 식별 문자열을 담아 예외를 던진다 -- 그래야 여기서 지금 사용자가 쓰는
    # 언어에 맞는 문구를 찾아 보여줄 수 있다.
    known_errors = {
        self_update._ERROR_NOT_SUPPORTED: "update.error_not_supported",
        self_update._ERROR_NO_EXE_IN_ZIP: "update.error_no_exe_in_zip",
    }
    return i18n.t(known_errors[str(exc)], lang) if str(exc) in known_errors else str(exc)


def _start_update(icon: pystray.Icon) -> None:
    """새 버전을 다운로드해서 실제로 적용한다(Windows에서만 가능). 그 외
    환경에서는 그냥 릴리즈 페이지를 브라우저로 열어준다. 이 함수는
    _update_available_version에 이미 새 버전 정보가 들어있다고 가정하고
    동작한다 -- "이미 최신 버전입니다" 같은 경우를 확인해서 알려주는 건
    이 함수를 부르기 전에 호출하는 쪽에서 이미 처리했다는 뜻이다."""
    if not can_self_update():
        webbrowser.open(RELEASES_URL)
        return

    global _update_in_progress
    _update_in_progress = True
    icon.update_menu()

    def worker():
        global _update_in_progress
        lang = Config.load().language
        try:
            icon.notify(i18n.t("notify.update_downloading", lang), i18n.t("notify.update_title", lang))
            apply_update()
        except Exception as exc:
            _update_in_progress = False
            icon.update_menu()
            stage = getattr(exc, "stage", None)
            self_update.log_update_failure(stage or "update", self_update.describe_error(exc))
            cause_text = _update_cause_text(exc, lang)
            if stage:
                message = i18n.t(
                    "notify.update_failed_stage_msg", lang, stage=i18n.t(f"update.stage.{stage}", lang), cause=cause_text
                )
            else:
                message = i18n.t("notify.update_failed_msg", lang, error=cause_text)
            icon.notify(message, i18n.t("notify.update_failed_title", lang))
            # 뭐가 문제였든 상관없이(지금 자동 업데이트 방식이 생기기 전의
            # 아주 오래된 설치본이라거나, 네트워크가 잠깐 끊겼다거나, 권한
            # 문제라거나) 알림 문구 하나만 띄워서는 사용자가 다음에 뭘 해야
            # 할지 알 수가 없다. 그래서 (Windows가 아니거나 소스로 직접
            # 실행 중일 때 이미 하고 있는 것과 똑같이) 릴리즈 페이지를
            # 자동으로 열어줘서, 자동 업데이트가 실패해도 최소한 수동으로
            # 다운로드하는 길은 클릭 한 번이면 바로 갈 수 있게 해둔다.
            webbrowser.open(RELEASES_URL)
            return
        # apply_update()는 다운로드한 파일을 임시로 저장해두고, "이
        # 프로세스(PID)가 완전히 종료되기를" 기다리는 도우미 프로세스를
        # 하나 띄우는 것까지만 했다. 그러니 이제 이 프로세스가 실제로
        # 종료돼야 하는데, 그건 트레이 메뉴의 "종료" 버튼을 눌렀을 때와
        # 똑같은 방법으로 한다 -- 안 그러면 도우미가 영원히 기다리기만
        # 한다.
        icon.stop()
        shutdown_gui()

    threading.Thread(target=worker, daemon=True).start()


def _on_update_click(icon: pystray.Icon, item) -> None:
    global _update_checking

    if _update_in_progress or _update_checking:
        return

    if _update_available_version is not None:
        # 이미 알고 있는 정보가 있으면(주기적으로 도는 확인 루프가 이미
        # 찾아놨거나, 조금 전에 수동으로 확인해봤거나) 바로 다운로드/적용
        # 단계로 넘어간다.
        _start_update(icon)
        return

    # 아직 아무것도 모르는 상태: 이번 클릭 자체가 "지금 바로 확인해보기"
    # 동작이 된다 -- 다음 주기적 확인이 돌 때까지 기다리지 않는다.
    _update_checking = True
    icon.update_menu()

    def worker():
        global _update_available_version, _update_checking
        lang = Config.load().language
        try:
            version = check_for_update()
        except Exception as exc:
            _update_checking = False
            icon.update_menu()
            self_update.log_update_failure("check", self_update.describe_error(exc))
            icon.notify(
                i18n.t("notify.check_failed_msg", lang, cause=_update_cause_text(exc, lang)),
                i18n.t("notify.check_title", lang),
            )
            return
        _update_checking = False
        if version is None:
            icon.update_menu()
            icon.notify(i18n.t("notify.up_to_date_msg", lang, version=__version__), i18n.t("notify.check_title", lang))
            return
        _update_available_version = version
        _update_notified_versions.add(version)  # 이 버전에 대해 주기적 확인 루프가 또 알림을 띄우지 않도록 미리 등록해둠
        icon.update_menu()
        _start_update(icon)

    threading.Thread(target=worker, daemon=True).start()


def _update_check_loop(icon: pystray.Icon) -> None:
    """사용량 갱신 루프와는 완전히 독립적으로 돈다 -- 새 릴리즈가 나왔는지
    확인하는 주기는 사용자가 원하는 사용량 갱신 주기(config.refresh_seconds)와
    아무 상관이 없기 때문에, 일부러 그 값을 같이 쓰지 않는다."""
    global _update_available_version
    if runtime.preview:
        return
    while True:
        try:
            version = check_for_update()
            # 확인이 실패하면 check_for_update()가 예외를 올려 아래 except로
            # 가므로, 이미 찾아둔 새 버전 정보는 그대로 남는다. None("최신
            # 버전임")일 때도 덮어쓰지 않는다 -- 실행 중에 이미 알게 된 새
            # 버전이 다시 "없던 일"이 될 수는 없으니, 새 버전을 찾았을 때만
            # 갱신한다.
            if version is not None:
                _update_available_version = version
            if version is not None and version not in _update_notified_versions:
                _update_notified_versions.add(version)
                lang = Config.load().language
                action = (
                    i18n.t("notify.new_version_action_self", lang)
                    if can_self_update()
                    else i18n.t("notify.new_version_action_download", lang)
                )
                try:
                    icon.notify(
                        i18n.t("notify.new_version_available_msg", lang, version=version, action=action),
                        i18n.t("notify.new_version_available_title", lang),
                    )
                except Exception:
                    pass
            icon.update_menu()
        except Exception as exc:
            # _refresh_loop와 같은 이유 -- 여기서 예외 하나 때문에 이 데몬
            # 스레드가 조용히 죽으면, 그 뒤로는 업데이트 확인이 영영 안 돈다.
            # 자동 확인 실패는 알림을 띄우지 않고(6시간마다 뜨면 귀찮다) 기록만 남긴다.
            self_update.log_update_failure("check", self_update.describe_error(exc))
        time.sleep(_UPDATE_CHECK_INTERVAL_SECONDS)


def _announce_started(icon: pystray.Icon) -> None:
    """pystray의 setup= 콜백이다: 이 아이콘이 그냥 만들어지기만 한 게
    아니라 실제로 트레이에 등록까지 끝난 시점에만 호출된다는 게 중요하다
    -- 그보다 더 일찍 icon.notify()를 부르면, 그 알림(풍선/토스트)을 붙일
    OS 쪽 트레이 항목이 아직 없어서 제대로 동작한다는 보장이 없다.

    로그인 전에는 트레이 아이콘을 찾지 않아도 서비스를 고를 수 있게 팝업을 연다."""
    icon.visible = True
    if _logged_out:
        if not runtime.multi_service():
            _on_open(icon, None)
        elif runtime.service == "claude" and not _last_error and not has_saved_session():
            # 기본값 claude와 명시적 로그아웃 none을 구분해 최초 한 번만 연다.
            Config.modify(lambda config: setattr(config, "last_service", "none"))
            runtime.service = "none"
            _on_open(icon, None)
        if runtime.multi_service() and _last_error == "session.expired":
            lang = Config.load().language
            icon.notify(i18n.t("connection.expired", lang), _tray_title(lang))
        if not _previous_update_failed:
            return
    try:
        lang = Config.load().language
        if _previous_update_failed:
            icon.notify(i18n.t("notify.update_apply_failed_msg", lang), i18n.t("notify.update_failed_title", lang))
        else:
            icon.notify(i18n.t("notify.started_msg", lang), _tray_title(lang))
    except Exception:
        pass


def _run_tray(icon: pystray.Icon) -> None:
    threading.Thread(target=_refresh_loop, args=(icon,), daemon=True).start()
    threading.Thread(target=_update_check_loop, args=(icon,), daemon=True).start()
    icon.run(setup=_announce_started)


def _cancel_login(icon, item):
    pending = _pending_login
    if pending:
        pending[1].set()


def _build_menu() -> pystray.Menu:
    """메뉴 항목 이름을 고정된 글자가 아니라 함수(호출할 때마다 값을 다시
    계산하는 콜러블, callable)로 만들었다 -- pystray는 메뉴를 화면에
    보여줄 때마다 이 함수를 다시 실행해서 최신 값을 가져온다. 그래서
    설정에서 언어를 바꾸면, 따로 뭔가를 새로고침하지 않아도 다음번에
    트레이 아이콘을 우클릭할 때 바로 새 언어로 보인다."""
    return pystray.Menu(
        pystray.MenuItem(lambda item: i18n.t("tray.open", Config.load().language), _on_open, default=True),
        pystray.MenuItem(lambda item: i18n.t("login.cancel", Config.load().language), _cancel_login,
                         visible=lambda item: _pending_login is not None),
        pystray.MenuItem(lambda item: i18n.t("tray.settings", Config.load().language), _on_settings),
        pystray.MenuItem(
            lambda item: i18n.t("tray.strip", Config.load().language),
            _on_toggle_strip,
            checked=lambda item: Config.load().strip_visible,
            visible=_IS_WINDOWS,
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(_update_menu_text, _on_update_click, enabled=_update_menu_enabled, visible=not runtime.preview),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(lambda item: i18n.t("tray.quit", Config.load().language), _on_quit),
    )


def _notify_already_running() -> None:
    """pywebview 팝업이 아니라 그냥 OS의 기본 메시지 박스를 하나 띄운다 --
    이 함수가 불리는 시점은 init_gui()/run_gui_loop()가 아직 시작도 안 한
    아주 이른 시점이고, 어차피 이 프로세스는 곧바로 종료될 거라서, 이 한
    줄 메시지를 보여주려고 앱 전체의 webview 관련 기능을 새로 띄우는 건
    낭비다. tkinter는 파이썬 자체에 기본으로 들어있는 라이브러리라서
    (팝업 화면을 전부 pywebview로 옮긴 뒤에도 이것 때문에 새 의존성을
    추가할 필요는 없다), 아직 아무 것도 준비 안 된 이 시점에 뭔가를
    멈춰서 기다리는 대화상자를 보여줘야 하는 유일한 곳에서는 이렇게
    tkinter를 그대로 쓴다."""
    import tkinter
    from tkinter import messagebox

    lang = Config.load().language
    root = tkinter.Tk()
    root.withdraw()
    try:
        title = _tray_title(lang, "none" if runtime.multi_service() else None)
        messagebox.showinfo(title, i18n.t("dup.already_running_msg", lang))
    finally:
        root.destroy()


def _notify_startup_failed(error: Exception) -> None:
    """시작 과정(로그인, 첫 사용량 조회 등)이 실패하면 부르는 함수. 이게
    없으면 무슨 일이 생기는지: bootstrap()은 데몬 스레드(daemon thread,
    메인 스레드가 끝나면 미처 다 못 끝내도 그냥 같이 죽어버리는 보조
    스레드)라서, 여기서 예외가 나도 파이썬 기본 동작은 그냥 콘솔(터미널
    화면)에 에러 내용을 찍어주는 것뿐이다. 그런데 배포용 exe는
    "--windowed"(콘솔 창 자체가 없는) 방식으로 빌드돼 있어서, 그 에러
    출력이 갈 곳이 아예 없다 -- 사용자 입장에서는 스플래시 화면이
    반짝하고 나타났다 사라지고, 트레이 아이콘도 안 뜨고, 에러 메시지도
    전혀 없이 그냥 프로그램이 조용히 종료돼버린 것처럼 보인다("실행했는데
    아무것도 안 뜬다"). _notify_already_running()과 같은 이유로 여기서도
    tkinter의 기본 메시지 박스를 쓴다 -- 아직 pywebview 관련 기능이 하나도
    제대로 준비되지 않았을 수 있는 상황이라서다.

    가장 흔한 원인은 처음 실행하는 컴퓨터에 로그인용 실제 Chrome이 설치돼
    있지 않은 경우라서, 메시지 문구에 그 가능성을 안내 문구로 같이
    적어둔다(정확한 원인이 아니어도 큰 문제는 없다 -- 실제 에러 메시지
    원문도 같이 보여주기 때문이다)."""
    import tkinter
    from tkinter import messagebox

    lang = Config.load().language
    root = tkinter.Tk()
    root.withdraw()
    # 시작 재시도 동안엔 맨 위에 떠 있던 스플래시 대신 트레이만 있어서, 그대로
    # 띄우면 이 창이 다른 창들 뒤에 숨어 앱이 멈춘 것처럼 보인다.
    root.attributes("-topmost", True)
    try:
        messagebox.showerror(
            i18n.t("startup.failed_title", lang), i18n.t("startup.failed_msg", lang, error=str(error)), parent=root
        )
    finally:
        root.destroy()


# 시작할 때 첫 조회가 일시적인 오류로 실패하면 이 간격(초)으로 다시 시도한다 --
# 처음 시도까지 합쳐 최대 5번, 약 2분. 예전엔 한 번만 실패해도 앱이 꺼져서,
# 자동 시작 직후 Wi-Fi가 아직 안 붙은 PC에서는 위젯이 꺼진 채로 남았다.
_STARTUP_RETRY_DELAYS = (10, 20, 30, 60)


def _initial_fetch(splash, on_first_failure: Optional[Callable[[], None]] = None) -> Optional[UsageData]:
    """저장된 세션만 조회한다. 세션이 없으면 서비스 선택 화면을 연다."""
    if runtime.service == "none" or (runtime.service == "claude" and not has_saved_session()):
        return None

    def fetch():
        return _fetch_with_relogin(before_login=lambda: close_splash(splash))

    for delay in _STARTUP_RETRY_DELAYS:
        try:
            return fetch()
        except (_LoginCancelledError, SessionExpiredError):
            # 로그인 창을 닫았거나 로그인 직후에도 세션이 거부된 경우 -- 다시
            # 시도하면 로그인 창이 또 뜨므로 지금처럼 바로 넘긴다.
            raise
        except Exception as exc:
            error_log.log_failure("startup", exc)
            if on_first_failure is not None:
                on_first_failure()
                on_first_failure = None
            if isinstance(exc, codex_fetcher.CodexError) and str(exc) in ("codex.unavailable", "codex.incomplete"):
                raise
            time.sleep(delay)
    return fetch()


def run() -> None:
    """예전에는 pywebview의 이벤트 루프(run_gui_loop)가 시작되기도 전에,
    로그인 확인과 첫 사용량 조회를 메인 스레드에서 그대로 멈춰서 기다렸다
    -- 그래서 그 시간 동안은 화면에 창이 하나도 없었고, 프로그램이 그냥
    조용히 실행에 실패한 건지 구분할 방법이 없었다. 지금은 순서를 바꿔서:
    먼저 스플래시(잠깐 뜨는 로딩 화면)를 띄우고, 시간이 걸리는 작업은
    백그라운드 스레드로 옮기고, run_gui_loop()를 바로 시작해서 스플래시가
    실제로 화면에 그려지게 한다 (webview.create_window()/destroy()는
    메인 스레드가 아닌 다른 스레드에서 불러도 안전하다고 공식적으로
    문서화돼 있다 -- webui.py 맨 위 설명 참고)."""
    global _latest_usage, _previous_update_failed
    runtime.configure()
    if not single_instance.acquire():
        # 이미 다른 인스턴스(같은 프로그램의 다른 실행 중인 복사본)가 이
        # 잠금을 갖고 있다는 뜻이다 -- exe를 두 번 실행하면(습관적으로 다시
        # 더블클릭하거나, 자동 시작과 수동 실행이 우연히 겹치거나, 이미
        # 구버전이 실행 중인데 새로 받은 exe를 또 실행하거나 등) 예전에는
        # 서로 아무 관련 없는 두 번째 프로세스가 통째로 하나 더 생겨서,
        # 트레이 아이콘도 두 개가 되고 각자 PyInstaller onefile 방식이 쓰는
        # 임시 폴더도 따로 만들다가 서로 부딪히곤 했다. 그냥 종료하는 것
        # 자체로 문제는 해결되지만, 아무 설명 없이 조용히 종료하면
        # "더블클릭했는데 아무 반응이 없네?"처럼 보일 뿐이다 -- 앱의 GUI
        # 기능이 아직 하나도 안 켜진 이 시점에는, 그냥 메시지 박스 하나만
        # 띄워줘도 이유를 알려주기엔 충분하다.
        _notify_already_running()
        return
    _previous_update_failed = cleanup_stale_update_files()
    if _previous_update_failed:
        self_update.log_update_failure("replace", "new exe was left over; the old version was started instead")
    autostart.refresh_registered_path()
    if runtime.multi_service():
        service = Config.load().last_service
        runtime.service = service if service in ("claude", "codex") else "none"

    init_gui()
    lang = Config.load().language
    # 첫 실행의 기본 설정값 claude는 아직 로그인한 서비스가 아니다.
    initial_service = runtime.service
    if runtime.multi_service() and initial_service == "claude" and not has_saved_session():
        initial_service = "none"
    splash = show_splash(lang)

    def bootstrap():
        global _latest_usage, _logged_out, _last_error, _startup_waiting
        icon = pystray.Icon(
            "claude-usage-widget",
            build_logo_image()
            if _IS_WINDOWS and Config.load().strip_visible
            else build_icon_image(0, 0, style=Config.load().tray_icon_style, logged_out=True),
            _tray_title(Config.load().language, initial_service),
            _build_menu(),
        )
        early_tray = False

        def show_tray_while_waiting():
            # 인터넷이 안 되는 등으로 첫 조회가 실패했다. 재시도가 끝날 때까지
            # 스플래시를 돌리면 2분 넘게 화면을 가리므로, 스플래시는 닫고
            # 회색 트레이 아이콘을 먼저 띄워 앱이 살아 있다는 것만 보여준다.
            global _startup_waiting
            nonlocal early_tray
            _startup_waiting = True
            early_tray = True
            close_splash(splash)
            _update_icon(icon)
            threading.Thread(target=icon.run, kwargs={"setup": _announce_started}, daemon=True).start()

        try:
            try:
                _latest_usage = _initial_fetch(splash, on_first_failure=show_tray_while_waiting)
            except _LoginCancelledError as exc:
                _logged_out = True
                _last_error = str(exc)
            except Exception as exc:
                if not runtime.multi_service() or not early_tray:
                    raise
                # 일시적인 통신 실패는 로그아웃하지 않고 다음 갱신 때 다시 시도한다.
                error_log.log_failure("startup", exc)
                _last_error = _connection_error_key(exc)
                icon.notify(i18n.t(_last_error, lang), _tray_title(lang))
            else:
                if _latest_usage is None:
                    _logged_out = True
                else:
                    _record_history(_latest_usage)
                    _refresh_account_info()
        except Exception as exc:
            close_splash(splash)
            if early_tray:
                icon.stop()
            # 메시지 박스를 shutdown_gui()보다 반드시 먼저 불러야 한다 --
            # shutdown_gui()가 숨겨진 root 창을 없애버리면 메인 스레드의
            # run_gui_loop()가 바로 끝나면서 프로세스 전체가 종료되기
            # 시작하는데, 이 bootstrap()은 데몬 스레드라서 그 순간 메시지
            # 박스를 채 띄우기도 전에 강제로 같이 죽어버릴 수 있다.
            error_log.log_failure("startup", exc)
            _notify_startup_failed(exc)
            shutdown_gui()
            raise
        close_splash(splash)
        _startup_waiting = False

        # 실제 아이콘 이미지/툴팁은 로그아웃 상태까지 고려하는 _update_icon에
        # 맡긴다 (로그인 창을 닫고 시작한 경우엔 _latest_usage가 없다).
        _update_icon(icon)
        if early_tray:
            # 트레이는 연결을 기다리는 동안 이미 떠 있다 -- 갱신 루프만 시작한다.
            threading.Thread(target=_refresh_loop, args=(icon,), daemon=True).start()
            threading.Thread(target=_update_check_loop, args=(icon,), daemon=True).start()
        else:
            _run_tray(icon)

    threading.Thread(target=bootstrap, daemon=True).start()
    run_gui_loop()


if __name__ == "__main__":
    run()
