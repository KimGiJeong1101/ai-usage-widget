"""사용량 갱신·시작이 실패한 기록을 error.log에 남긴다.

예전엔 실패 내용이 메모리에만 있어서, 사용량이 0%에 멈췄다는 제보가 와도 그 PC에서
무엇이 실패했는지 알 방법이 없었다. 형식은 update.log(self_update.log_update_failure)와 같다.
"""

import threading
from datetime import datetime

from usage_widget import __version__
from usage_widget.paths import error_log_path

_LOG_MAX_LINES = 200

# 자동 갱신과 수동 새로고침이 동시에 부를 수 있다(Claude만 쓰는 모드는 서비스 잠금이 없다).
_lock = threading.Lock()
# 갱신이 1분마다 같은 이유로 실패하면 줄이 금방 차므로, 내용이 바뀔 때만 남긴다.
# 조회(fetch)와 화면 전달(display)은 따로 센다 -- 섞이면 화면 전달만 실패했는데
# 다음 조회 성공 때 "refresh: recovered"가 찍힌다.
_last_detail: dict = {}


def _append(text: str) -> None:
    # 기록은 부가 정보라서, 쓰다가 실패해도(디스크·권한 문제) 원래 동작을 막지 않는다.
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} v{__version__} {text}".replace("\n", " ")
    path = error_log_path()
    try:
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        lines.append(line)
        path.write_text("\n".join(lines[-_LOG_MAX_LINES:]) + "\n", encoding="utf-8")
    except OSError:
        pass


def log_failure(stage: str, exc: BaseException, channel: str = "fetch") -> None:
    detail = f"{type(exc).__name__}: {exc}"
    with _lock:
        if _last_detail.get(channel) == detail:
            return
        _last_detail[channel] = detail
        _append(f"{stage}: {detail}")


def log_recovered(stage: str, channel: str = "fetch") -> None:
    """실패가 남아 있을 때만, 다시 성공했다는 한 줄을 남긴다(언제까지 실패했는지 알 수 있게)."""
    with _lock:
        if _last_detail.pop(channel, None) is None:
            return
        _append(f"{stage}: recovered")
