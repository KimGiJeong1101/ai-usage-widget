"""공통 설정(conftest.py)이 실제 외부 호출을 막는지 확인한다.

막는 설정이 빠지면 새로 쓰는 테스트가 실수로 GitHub에 요청하거나 Chrome을 띄워도 모른다.
"""

import httpx
import pytest

from usage_widget import auth, fetcher


def test_internet_requests_are_blocked():
    with pytest.raises(AssertionError, match="인터넷 요청"):
        httpx.get("https://api.github.com")
    with pytest.raises(AssertionError, match="인터넷 요청"):
        httpx.Client().get("https://api.github.com")


def test_chrome_is_blocked():
    for module in (fetcher, auth):
        with pytest.raises(AssertionError, match="Chrome"):
            module.sync_playwright()
