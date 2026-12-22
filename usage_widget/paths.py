"""설정 파일과 로그인 세션 파일을 어디에 저장할지 정하는 곳.

Windows/macOS/Linux마다 "사용자 데이터를 저장하기에 적절한 폴더" 위치가
다른데, 이 파일 하나만 보면 OS가 뭐든 상관없이 항상 같은 방식으로 경로를
구할 수 있다."""

from pathlib import Path

from platformdirs import user_data_dir

from usage_widget import runtime

APP_AUTHOR = "ClaudeUsageWidget"


def data_dir() -> Path:
    path = Path(user_data_dir(runtime.app_name(), APP_AUTHOR))
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return data_dir() / "config.json"


def session_state_path() -> Path:
    """로그인할 때 Playwright(브라우저 자동화 도구)가 저장해준 로그인 세션
    정보(쿠키 등)가 담긴 파일의 경로."""
    return data_dir() / "session_state.json"


def usage_history_path() -> Path:
    """사용량 기록(소진 예측·하루별 사용량용) SQLite 파일의 경로."""
    # 기존 Claude 기록은 이동하지 않고 Codex의 한도 변화만 별도로 쌓는다.
    if runtime.multi_service() and runtime.service == "codex":
        return data_dir() / "codex_usage_history.sqlite3"
    return data_dir() / "usage_history.sqlite3"


def update_log_path() -> Path:
    """업데이트 확인·적용이 실패한 기록을 남기는 텍스트 파일의 경로.
    보안 프로그램이 있는 PC에서 왜 실패했는지 사용자가 열어 보거나 보내 줄 수 있게 한다."""
    return data_dir() / "update.log"


def error_log_path() -> Path:
    """사용량 갱신·시작이 실패한 기록을 남기는 텍스트 파일의 경로(error_log.py)."""
    return data_dir() / "error.log"
