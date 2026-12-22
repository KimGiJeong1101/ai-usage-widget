# AI Usage Widget

AI 서비스(claude.ai, Codex)의 사용량 한도(5시간 세션, 주간)를 트레이 아이콘과 팝업으로 보여주는
Windows·macOS 데스크톱 위젯. Codex는 Windows에서만 켜진다(`runtime.official_codex`). 정식 Windows exe에는
release.yml이 받아 SHA-256을 확인한 Codex App Server가 들어간다. macOS는 아직 준비 중이다.
예전 이름은 Claude Usage Widget이고, 데이터 폴더 이름의 `ClaudeUsageWidget`은
기존 사용자 호환 때문에 그대로 둔다. macOS 앱은 v0.6.4부터 `AIUsageWidget.app`이다. Windows exe는 v0.6.3부터 `AIUsageWidget.exe`지만,
자동 업데이트는 실행 중인 exe를 그 자리에서 바꾸므로 기존 사용자는 `ClaudeUsageWidget.exe`가 남는다. 혼자 개발하는 공개 저장소다.
사람용 개발 안내는 DEVELOPMENT.md, 사용자 안내는 README.md(영문 README.en.md)에 있다.

## 기술 스택
- Python 3.10 이상 (CI·릴리즈는 3.12). 버전은 usage_widget/__init__.py의 `__version__`
- pystray (트레이 아이콘), Pillow (아이콘 그리기), pywebview (팝업 창, 화면은 HTML/CSS/JS)
- Playwright + 설치된 Google Chrome (`channel="chrome"`) — 로그인과 사용량 조회.
  번들 Chromium은 Cloudflare 봇 차단에 걸린다.
- httpx (GitHub 릴리즈 확인) + truststore (운영체제 인증서 저장소로 HTTPS 검증.
  회사 보안 프로그램이 넣은 인증서를 믿기 위함), platformdirs (사용자 데이터 폴더)
- 패키징: PyInstaller(단일 exe/app), WiX v5(MSI), macOS는 CI에서 .dmg

## 명령
- 설치: `pip install -e ".[test]"` (빌드까지 하려면 `.[build]`), `playwright install chromium`
- 실행: `python -m usage_widget.main`
- 테스트: `pytest tests/ -v` (Chrome·로그인·인터넷 없이 가짜 객체로 수 초 안에 끝남)
- 아이콘 다시 만들기: `python scripts/generate_app_icon.py`
- 빌드·릴리즈: `v*` 태그를 push하면 .github/workflows/release.yml이 Windows·macOS 빌드를
  만들어 GitHub Release에 올린다. 로컬 빌드 명령도 그 파일을 기준으로 한다.

## 폴더 구조
| 경로 | 무엇 | 왜 있나 |
|---|---|---|
| usage_widget/ | 앱 본체 | main.py가 진입점이자 스레드 조율 담당 |
| usage_widget/assets/web/ | 팝업 화면(HTML/CSS/JS) | webui.py가 pywebview로 띄우고 js_api로 연결 |
| usage_widget/assets/fonts/ | Pretendard 폰트 | 팝업 화면(common.css)과 트레이 아이콘 글자에 씀 |
| tests/ | pytest | 동시성·락·설정 저장처럼 눈으로 확인하기 어려운 로직의 회귀 방지 |
| scripts/ | 수동 실행 스크립트 | 앱 아이콘 생성 |
| installer/ | WiX 설정, 아이콘 | MSI 빌드용 |
| run.py | PyInstaller 진입점 | 패키지 밖에 둬야 빌드한 상태에서도 패키지를 import할 수 있음 |
| notes/ | 기획 메모 | 별도의 비공개 git 저장소. 바깥 저장소는 .gitignore로 무시 |

## 용어표
| 한글 | 코드에서 쓰는 단어 | 메모 |
|---|---|---|
| 사용량 | usage | UsageData, fetch_usage |
| 한도 | limit | LimitInfo. 종류는 kind |
| 5시간 세션 한도 | session (kind 값) | 아래 "로그인 세션"과 다른 개념 |
| 주간 한도 | weekly_all / weekly_scoped | scoped는 특정 모델 전용 |
| 리셋 시각 | resets_at, reset_at | 두 표기가 섞여 있음 |
| 로그인 세션 | session_state, sessionKey | 쿠키 파일. SessionExpiredError |
| 재로그인 | relogin | |
| 갱신 / 새로고침 | refresh | 자동 _refresh_loop, 수동 _manual_refresh |
| 한도 알림 | limit alert | 80·90% 기준 |
| 한도 리셋 알림 | reset alert | 80% 이상 썼던 한도가 리셋되면 |
| 사용량 기록 / 소진 예측 | usage history / forecast | UsageHistory, usage_history.sqlite3 |
| 팝업 | popup | 사용량 팝업(사용량·설정·로그인 안내 화면, 계정 메뉴)과 스플래시 |
| 트레이 아이콘 스타일 | tray_icon_style | donut, battery, bar, big_number, dual_bar. Windows는 미니 모드를 껐을 때만 씀(켜져 있으면 로고) |
| 미니 모드 (예전 이름: 한 줄 띠) | strip | Windows 작업표시줄 위의 세션·주간 사용량 작은 창. strip.html, update_strip, strip_visible |
| 투명도 | opacity | 유리 창이면 바탕 진하기, 아니면 창 전체 투명도. Windows만 |
| 업데이트 확인 / 자동 업데이트 | update_check / self_update | 확인만 하는 쪽과 실제 교체하는 쪽을 나눔 |

## 하지 말아야 할 것
- 화면 문구를 추가하면 usage_widget/i18n.py와 assets/web/i18n.js 중 해당하는 쪽에 넣는다.
  둘은 따로 관리되는 번역표다.
- 배포 파일 이름은 AIUsageWidget으로 시작한다. v0.6.0 이하의 자동 업데이트를 위해
  AIUsageWidget-win.zip과 같은 파일을 ClaudeUsageWidget-win.zip으로도 계속 올린다.
- WiX는 v5에 고정돼 있다(v6부터 유지보수 비용 약관 동의가 필요함). 올리지 않는다.
- Chrome을 띄우는 코드는 fetcher.browser_launch_lock을 거친다. 동시에 두 개가 뜨면 타임아웃이 난다.
