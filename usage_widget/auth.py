"""처음 한 번만 하는 브라우저 로그인 담당 파일.

여기서 로그인에 성공하면 그 결과로 생긴 로그인 세션 쿠키를 파일로 저장해두고,
그 이후로는(fetcher.py에서) 무거운 브라우저를 매번 새로 띄우지 않고 가벼운
HTTP 요청만으로 사용량을 확인할 수 있게 된다."""

import time

from playwright.sync_api import sync_playwright

from usage_widget import runtime
from usage_widget.fetcher import browser_launch_lock
from usage_widget.paths import session_state_path

USAGE_URL = "https://claude.ai/settings/usage"
SESSION_COOKIE_NAME = "sessionKey"

# 로그인 창을 이 시간 안에 끝내지 않으면 창을 닫고 "로그인 안 함"으로 끝낸다.
# 예전엔 제한이 없어서, 주말처럼 자리를 비운 사이 세션이 만료되면 로그인 창이
# (다른 창 뒤에 숨은 채로) 계속 떠 있었고, 그동안 browser_launch_lock을 붙잡고
# 있어서 자동 갱신과 새로고침(⟳)까지 전부 멈춰 있었다.
LOGIN_TIMEOUT_SECONDS = 10 * 60


def _has_session_cookie(context) -> bool:
    return any(c["name"] == SESSION_COOKIE_NAME for c in context.cookies())


def login_and_save_session(*, session_path=None, cancel=None) -> bool:
    """진짜 브라우저 창을 하나 띄워서 사용자가 직접 claude.ai에 로그인하게
    하고, 로그인이 끝나면 그때 생긴 쿠키/localStorage를
    session_state_path()가 가리키는 파일에 저장한다.

    로그인이 끝나서 새 세션이 저장됐으면 True, 사용자가 로그인을 끝내지
    않고 창을 닫아버렸거나 LOGIN_TIMEOUT_SECONDS 안에 로그인하지 않았으면
    False를 돌려준다. "세션 파일이 있는지"만 보고는
    이 둘을 구분할 수 없다 -- 세션이 만료돼서 불린 경우엔 낡은 세션 파일이
    그대로 남아있기 때문이다. 이걸 구분 못 하면, 호출하는 쪽이 "창을
    닫았다"를 "아직 로그인이 안 됐다"로 착각하고 로그인 창을 또 띄우게
    된다."""
    # fetcher.py의 headless Chrome 실행과 같은 락을 쓴다 -- 세션이 만료돼서
    # 백그라운드 자동갱신 스레드가 재로그인 창을 띄우려는 바로 그 순간에
    # 사용자가 수동 새로고침(또는 계정 전환)을 눌러도, 이 락 때문에 로그인
    # 창이 동시에 2개 뜨는 대신 순서대로 기다리게 된다.
    #
    # 락을 잡기 *전에* 미리 "파일이 이미 있었는지"를 기록해둔다 -- 이게
    # 중요한 이유: 이 함수는 세션이 만료/거부돼서(예: 403) 다시 로그인하라고
    # 불리는 경우가 많은데, 그럴 땐 세션 파일이 이미 존재하지만 그 내용이
    # 더 이상 유효하지 않다는 뜻이다. 만약 "락을 잡은 시점에 파일이
    # 존재하면 무조건 스킵"으로 판단해버리면, 이렇게 낡고 거부당한 세션이
    # 있는 경우 실제로는 로그인 창을 한 번도 새로 안 띄우고 매번 그
    # 고장난 세션으로만 재시도하게 돼서, 똑같은 에러가 영원히 반복된다.
    # 그래서 "이 함수가 불리기 전부터 파일이 있었는지"와 "락을 기다리는
    # 사이에 다른 스레드가 방금 새로 만들었는지"를 구분해야 한다 -- 후자일
    # 때만 스킵해도 안전하다(그때는 정말로 막 로그인이 끝난 직후니까).
    path = session_path or session_state_path()
    existed_before = path.exists()
    with browser_launch_lock:
        if not existed_before and path.exists():
            # 파일이 원래 없었는데 락을 기다리는 사이에 생겼다 -- 다른
            # 스레드가 방금 로그인을 끝냈다는 뜻이므로, 로그인 창을 또
            # 띄우지 않고 그냥 넘어간다.
            return True
        with sync_playwright() as p:
            # Playwright에 기본으로 딸려오는 "Chrome for Testing" 브라우저가
            # 아니라, 사용자 컴퓨터에 실제로 설치돼있는 정품 Chrome을 띄운다.
            # 안 그러면 claude.ai의 "너 사람 맞아?" 확인(봇 차단)에 걸려서
            # 로그인 화면이 계속 반복된다.
            browser = p.chromium.launch(
                headless=False,
                channel="chrome",
                args=["--disable-blink-features=AutomationControlled"],
            )
            try:
                context = browser.new_context(viewport=None)
                page = context.new_page()
                try:
                    page.goto(USAGE_URL)
                except Exception:
                    if cancel is not None and (cancel.is_set() or page.is_closed()):
                        return False
                    raise

                # claude.ai는 로그인이 성공하면 "sessionKey"라는 쿠키를 만들어준다.
                # "로그인 성공했는지"를 페이지 주소(URL)로 판단하지 않고 이 쿠키가
                # 생겼는지를 주기적으로 확인하는 이유: goto(USAGE_URL)로 이동한
                # 시점엔 로그인 여부와 상관없이 이미 주소는 USAGE_URL이라 URL만
                # 봐서는 구분이 안 되고, 로그인하는 동안 여러 중간 화면을 거쳐갈 수도
                # 있기 때문이다.
                deadline = time.monotonic() + LOGIN_TIMEOUT_SECONDS
                try:
                    while not _has_session_cookie(context):
                        if cancel is not None and (cancel.is_set() or page.is_closed()):
                            return False
                        if time.monotonic() >= deadline:
                            if cancel is not None:
                                raise TimeoutError
                            return False  # 시간 안에 로그인 안 함 -- 아래 finally가 창을 닫는다
                        time.sleep(1)
                except Exception:
                    if cancel is not None and not (cancel.is_set() or page.is_closed() or not browser.is_connected()):
                        raise
                    return False  # 로그인이 끝나기 전에 사용자가 브라우저 창을 닫아버린 경우

                # 로그인이 끝나면 Settings > Usage 화면이 아니라 다른 화면(예: 채팅
                # 첫 화면)에 있을 수도 있으니, 여기서 다시 한번 명시적으로 이동한다.
                # goto()는 페이지의 "load"(다 불러왔다) 이벤트까지만 기다리는데,
                # claude.ai는 웹소켓이나 폴링 같은 백그라운드 통신을 끊임없이 계속
                # 하기 때문에, 그보다 더 엄격한 "networkidle"(네트워크가 완전히
                # 조용해질 때까지)을 기다리면 그냥 시간 초과로 실패한다.
                # 개발용은 인증 직후의 화면 이동과 충돌해 저장까지 건너뛰지 않도록
                # 세션을 바로 저장한다. 사용량은 이후 fetch_usage에서 별도로 확인한다.
                if not runtime.multi_service():
                    page.goto(USAGE_URL)

                context.storage_state(path=str(path))
                return True
            finally:
                # try/finally로 감싸는 이유: 로그인 쿠키가 생긴 뒤에도(위 while
                # 루프를 빠져나온 뒤에도) page.goto()나 storage_state() 저장이
                # 실패할 수 있다(예: 네트워크가 잠깐 끊기거나 디스크 쓰기 실패).
                # 이런 경우에도 browser.close()가 항상 불려야, 띄워놓은 Chrome
                # 창이 고아 프로세스로 계속 남아있는 걸 막을 수 있다.
                browser.close()


def has_saved_session() -> bool:
    return session_state_path().exists()
