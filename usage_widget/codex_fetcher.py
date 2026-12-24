"""개발용 위젯 전용 App Server로 ChatGPT 로그인과 사용량 조회를 처리한다."""

import json
import os
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from usage_widget import __version__, error_log, runtime
from usage_widget.fetcher import AccountInfo, LimitInfo, SessionExpiredError, UsageData
from usage_widget.paths import data_dir


login_pending = threading.Event()


class CodexError(Exception):
    """인증값이 들어갈 수 있는 서버 응답 대신 번역 키만 화면에 전달한다."""


class LoginCancelled(Exception):
    """브라우저 탭의 닫힘을 알 수 없어 위젯에서 취소한 경우."""


def _home() -> Path:
    if not runtime.multi_service():
        raise CodexError("codex.unavailable")
    if not runtime.dev:
        return data_dir() / "codex"
    # 독립 로그인 검증에서 만든 전용 저장소를 그대로 사용한다.
    return data_dir() / "codex-probe-01780"


def _executable() -> Path:
    if getattr(sys, "frozen", False) and not runtime.dev:
        # 패키지 밖의 실행 파일이나 사용자가 설치한 CLI로 대체하지 않는다.
        return Path(sys._MEIPASS) / "codex" / "codex-app-server-x86_64-pc-windows-msvc.exe"
    build = (Path(sys.executable).parent.parent if getattr(sys, "frozen", False)
             else Path(__file__).resolve().parents[1] / "build")
    return build / "codex-probe-01780" / "codex-app-server-x86_64-pc-windows-msvc.exe"


def auth_path() -> Path:
    return _home() / "auth.json"


def has_saved_session() -> bool:
    return auth_path().is_file()


def disconnect() -> None:
    # 다른 Codex 클라이언트의 인증을 취소하지 않고 위젯 전용 로그인만 해제한다.
    auth_path().unlink(missing_ok=True)


def _parse_usage(limits: dict) -> UsageData:
    windows = {}
    for key in ("primary", "secondary"):
        window = limits.get(key)
        if isinstance(window, dict):
            windows[window.get("windowDurationMins")] = window

    def limit(minutes, kind):
        window = windows.get(minutes, {})
        percent = window.get("usedPercent")
        reset = window.get("resetsAt")
        if type(percent) not in (int, float) or not 0 <= percent <= 100:
            raise CodexError("codex.incomplete")
        if reset is not None and type(reset) not in (int, float):
            raise CodexError("codex.incomplete")
        return LimitInfo(kind, round(percent), datetime.fromtimestamp(reset) if reset is not None else None)

    # 응답 순서가 바뀌어도 실제 집계 기간으로 구분한다.
    session = limit(300, "session")
    week = limit(10080, "weekly_all")
    return UsageData(session.percent, week.percent, [session, week])


class _Server:
    def __init__(self, process):
        self.process = process
        self.messages = queue.Queue()
        self.request_id = 0
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            for line in self.process.stdout:
                self.messages.put(json.loads(line))
        except (ValueError, OSError) as exc:
            # 기다리던 쪽은 codex.failed만 알게 되므로, 끊긴 이유(이상한 줄·연결 끊김)는 따로 남긴다.
            error_log.log_failure("codex_read", exc)
        finally:
            self.messages.put(None)

    def _wait(self, matches, timeout, cancel=None):
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise queue.Empty
            if cancel is not None and cancel.is_set():
                raise LoginCancelled
            try:
                message = self.messages.get(timeout=min(remaining, 0.25) if cancel is not None else remaining)
            except queue.Empty:
                if cancel is None:
                    raise
                continue
            if not isinstance(message, dict):
                raise CodexError("codex.failed")
            if matches(message):
                return message

    def _send(self, message):
        self.process.stdin.write((json.dumps(message) + "\n").encode())
        self.process.stdin.flush()

    def call(self, method, params=None):
        self.request_id += 1
        request = {"method": method, "id": self.request_id}
        if params is not None:
            request["params"] = params
        self._send(request)
        reply = self._wait(lambda m: m.get("id") == self.request_id and "method" not in m, 45)
        if "error" in reply:
            raise CodexError("codex.failed")
        return reply["result"]

    def initialize(self, home):
        info = self.call("initialize", {"clientInfo": {"name": "usage_widget", "version": __version__}})
        if info.get("codexHome") and Path(info["codexHome"]).resolve() != home.resolve():
            raise CodexError("codex.unavailable")
        self._send({"method": "initialized"})

    def login(self, cancel=None):
        result = self.call("account/login/start", {"type": "chatgpt"})
        url = urlsplit(result["authUrl"])
        if url.scheme != "https" or url.hostname not in ("auth.openai.com", "chatgpt.com", "auth0.openai.com", "accounts.openai.com"):
            raise CodexError("codex.failed")
        os.startfile(result["authUrl"])
        try:
            reply = self._wait(
                lambda m: m.get("method") == "account/login/completed"
                and m["params"].get("loginId") == result["loginId"], 300, cancel,
            )
        except LoginCancelled:
            self.call("account/login/cancel", {"loginId": result["loginId"]})
            raise
        except queue.Empty:
            self.call("account/login/cancel", {"loginId": result["loginId"]})
            raise CodexError("codex.timeout") from None
        if not reply["params"]["success"]:
            raise CodexError("codex.failed")


def fetch(allow_login=False, change_account=False, *, home=None, cancel=None) -> tuple[UsageData, AccountInfo]:
    default_home = _home()
    home = home or default_home
    exe = _executable()
    if sys.platform != "win32" or not exe.is_file():
        raise CodexError("codex.unavailable")
    # 부모 Codex의 인증 환경과 CLI 경로를 자식에게 넘기지 않는다.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("CODEX_", "OPENAI_", "CHATGPT_"))}
    env.update(CODEX_HOME=str(home), RUST_LOG="off", PATH=os.path.join(os.environ["SystemRoot"], "System32"))
    home.mkdir(parents=True, exist_ok=True)
    try:
        with subprocess.Popen(
            [str(exe), "-c", 'cli_auth_credentials_store="file"'], cwd=home, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ) as process:
            try:
                server = _Server(process)
                server.initialize(home)
                account = server.call("account/read", {"refreshToken": False})["account"]
                if allow_login and (not account or change_account):
                    login_pending.set()
                    try:
                        if cancel is not None and cancel.is_set():
                            raise LoginCancelled
                        server.login(cancel)
                    finally:
                        login_pending.clear()
                    account = server.call("account/read", {"refreshToken": False})["account"]
                if not account or account.get("type") != "chatgpt":
                    raise SessionExpiredError("codex.expired")
                limits = server.call("account/rateLimits/read")["rateLimits"]
                return _parse_usage(limits), AccountInfo(email=account.get("email") or "")
            finally:
                process.stdin.close()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
    except (OSError, queue.Empty, KeyError, ValueError, TypeError, AttributeError, OverflowError):
        raise CodexError("codex.failed") from None
