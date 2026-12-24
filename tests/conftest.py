import subprocess
from types import SimpleNamespace

import httpx
import pytest

from usage_widget import auth, codex_fetcher, error_log, fetcher, paths


def _no_real_server(*args, **kwargs):
    raise AssertionError("테스트가 실제 Codex App Server를 띄우려 했다")


def _no_real_request(*args, **kwargs):
    raise AssertionError("테스트가 실제 인터넷 요청(GitHub 등)을 보내려 했다")


def _no_real_browser(*args, **kwargs):
    raise AssertionError("테스트가 실제 Chrome을 띄우려 했다")


@pytest.fixture(autouse=True)
def isolate_user_data(tmp_path, monkeypatch):
    # 정식 Windows는 Codex가 켜져 있어서, 막지 않으면 이 PC의 실제 데이터 폴더(로그인·기록)를
    # 읽고 쓰고, build 폴더의 서버로 진짜 조회까지 한다. 개별 테스트가 다시 바꾸면 그쪽이 우선한다.
    monkeypatch.setattr(paths, "user_data_dir", lambda name, author: tmp_path / "user-data" / author / name)
    monkeypatch.setattr(codex_fetcher, "subprocess", SimpleNamespace(**{**vars(subprocess), "Popen": _no_real_server}))
    # 업데이트 확인(GitHub)과 claude.ai 조회·로그인(Chrome)도 실제로 나가지 않게 막는다.
    for name in ("get", "post", "head", "request", "stream"):
        monkeypatch.setattr(httpx, name, _no_real_request)
    monkeypatch.setattr(httpx.Client, "send", _no_real_request)
    monkeypatch.setattr(fetcher, "sync_playwright", _no_real_browser)
    monkeypatch.setattr(auth, "sync_playwright", _no_real_browser)
    # "같은 실패는 한 번만 기록" 상태가 앞 테스트에서 넘어오지 않게 비운다.
    monkeypatch.setattr(error_log, "_last_detail", {})
