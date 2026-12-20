import subprocess
from types import SimpleNamespace

import pytest

from usage_widget import codex_fetcher, paths


def _no_real_server(*args, **kwargs):
    raise AssertionError("테스트가 실제 Codex App Server를 띄우려 했다")


@pytest.fixture(autouse=True)
def isolate_user_data(tmp_path, monkeypatch):
    # 정식 Windows는 Codex가 켜져 있어서, 막지 않으면 이 PC의 실제 데이터 폴더(로그인·기록)를
    # 읽고 쓰고, build 폴더의 서버로 진짜 조회까지 한다. 개별 테스트가 다시 바꾸면 그쪽이 우선한다.
    monkeypatch.setattr(paths, "user_data_dir", lambda name, author: tmp_path / "user-data" / author / name)
    monkeypatch.setattr(codex_fetcher, "subprocess", SimpleNamespace(**{**vars(subprocess), "Popen": _no_real_server}))
