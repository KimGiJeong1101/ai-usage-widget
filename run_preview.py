"""설치 검증본은 인수 없이 열어도 실사용·개발용 저장소와 분리한다."""

import sys

from usage_widget import codex_fetcher, main, runtime
from usage_widget.fetcher import SessionExpiredError

if __name__ == "__main__":
    runtime.preview = True
    # 검증 실행은 인증 창이나 트레이를 열지 않고 종료 코드만 반환한다.
    if sys.argv[1:] == ["--check-codex"]:
        try:
            codex_fetcher.fetch()
        except SessionExpiredError:
            sys.exit(10)
        except codex_fetcher.CodexError:
            sys.exit(20)
        sys.exit(0)
    main.run()
