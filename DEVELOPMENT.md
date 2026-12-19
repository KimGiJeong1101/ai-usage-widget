# 개발 환경 세팅 가이드

다른 PC(노트북 등)에서 이 프로젝트를 이어서 개발할 때 참고하는 문서입니다.
팀 동료에게 배포용 실행 파일을 안내하는 문서는 [README.md](README.md)를 참고하세요 —
이 문서는 **소스 코드를 직접 열어서 수정/실행**하는 개발자 관점의 세팅 가이드입니다.

## 1. 사전 준비물

- **Python 3.10 이상**
- **Google Chrome** (일반 설치본) — claude.ai 로그인 시 Playwright가 번들 Chromium이
  아니라 실제로 설치된 Chrome을 `channel="chrome"`으로 띄웁니다. Chromium만으로는
  Cloudflare 봇 감지에 걸려서 로그인이 안 됩니다.
- **Git**
- (Windows) 별도 설치 불필요 — WebView2 런타임은 Windows 10 21H2 이상 / Windows 11에
  기본 내장돼 있습니다.
- 에디터는 VS Code + Claude Code 확장 사용을 권장합니다 (이 프로젝트가 그렇게 개발돼
  왔습니다). 필수는 아닙니다.

## 2. 클론 & 가상환경

```bash
git clone https://github.com/KimGiJeong1101/ai-usage-widget.git
cd ai-usage-widget

python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate  # macOS/Linux
```

## 3. 의존성 설치

```bash
pip install -e ".[build]"
playwright install chromium
```

`-e .`은 이 저장소를 "editable" 모드로 설치합니다 — 코드를 고치면 재설치 없이 바로
반영됩니다. `[build]`는 PyInstaller까지 같이 설치합니다(패키징까지 해볼 계획이 없다면
그냥 `pip install -e .`만 해도 됩니다). `playwright install chromium`은 Playwright의
드라이버를 받는 것으로, 실제 로그인/조회에 쓰이는 건 위에서 설치한 시스템 Chrome이지만
Playwright 자체가 동작하려면 필요합니다.

## 4. 실행

```bash
python -m usage_widget.main
```

저장된 세션이 없으면 서비스 선택 화면이 열립니다. **Claude로 로그인**을 누르면 Chrome이 열립니다. Windows 일반 실행에서는 **Codex로 로그인**도 켜집니다.
정식 exe에는 release.yml이 받아 해시를 확인한 App Server가 들어 있습니다. 소스로 실행할 때는 아래처럼
`build/codex-probe-01780`에 App Server를 둬야 Codex 조회가 됩니다. macOS는 Codex가 준비 중으로 표시됩니다.
**PC마다 별도로 로그인해야 합니다** — 세션 쿠키가 로컬에 저장되는 방식이라 다른 PC로
자동으로 옮겨가지 않습니다 (아래 5번 참고).

### 실사용 위젯과 개발용 위젯 함께 실행하기

Windows PowerShell에서 개발용 워크트리로 이동한 뒤 다음 명령을 실행합니다.

```powershell
.\run-dev.ps1
```

스크립트는 현재 워크트리의 `.venv`, 원본 저장소의 `.venv`, 현재 터미널의
`python` 순서로 찾습니다. 다른 운영체제나 활성화한 Python 환경에서는
`python -m usage_widget.main --dev`로 실행해도 됩니다.

**`--dev`를 생략하면 개발용 폴더에서도 실사용 데이터가 열립니다.**
트레이 설명과 팝업 제목의 [개발용] 표시를 확인하세요.
처음에는 별도로 로그인합니다. 같은 계정을 쓰면 서버 사용량은 같고 조회는 각각 수행합니다.

실사용과 개발용은 한 개씩 실행할 수 있습니다. 개발용은 아래 표의 마지막 폴더만
`ClaudeUsageWidgetDev`로 바꾼 위치에 설정, 로그인, 기록, 업데이트 로그를 저장합니다.
개발용에서는 자동 업데이트를 적용하지 않습니다. Windows 자동 시작도 별도로
등록됩니다. 워크트리를 옮기거나 삭제하기 전에 개발용 설정에서 자동 시작을 꺼 주세요.

### Windows 개발용 위젯에서 Codex 사용하기

1. [공식 Windows x64 App Server v0.178.0](https://github.com/openai/codex/releases/tag/rust-v0.178.0)의
   `codex-app-server-x86_64-pc-windows-msvc.exe.zip`을 받습니다.
   압축 파일의 SHA-256은 `ef68bf53e24a2dbc3c8b3c144b3da03f1c670695d7777bed8cf5cb41ce18df2a`입니다.
2. 실행 파일을 `build/codex-probe-01780/codex-app-server-x86_64-pc-windows-msvc.exe`에 둡니다.
   개발용 EXE는 `build/<빌드 폴더>/` 아래에서 `--dev`로 실행합니다.
3. `.\run-dev.ps1`을 실행해 **Codex로 로그인**을 선택합니다. Claude가 열리면 제목 아래
   계정 메뉴에서 **Codex로 전환**을 누릅니다. 처음 연결할 때는 기본 브라우저에서 ChatGPT에 로그인합니다.
4. 5시간과 주간 사용량이 표시되면 위젯을 다시 실행해도 Codex로 연결됩니다.
   미니 모드 왼쪽에는 현재 보고 있는 서비스 이름(Claude 또는 Codex)이 같은 너비로 표시됩니다.
   오른쪽에는 두 한도의 사용률과 초기화까지 남은 시간이 보입니다.
   계정 메뉴에서는 서비스 이름과 계정 정보를 구분하고, 연결 오류 알림에는 시도한 서비스가 표시됩니다.
   서비스 선택 전에는 공통 제목인 **사용량 위젯**을 사용합니다.

Windows 개발용(`--dev`)에서는 사용량·설정·로그인 창을 열면 미니 모드를 잠시 숨깁니다.
창을 고정한 동안에도 숨김을 유지하고, 닫으면 옮겨 둔 위치에 최신 상태로 돌아옵니다.
창 안에서 미니 모드를 직접 끄면 닫아도 나타나지 않습니다. 직접 껐다가 다시 켜면
기존 동작대로 작업표시줄 옆 기본 위치에 열립니다.

개발용 Claude는 `usage_history.sqlite3`, Codex는 `codex_usage_history.sqlite3`에
최근 8일의 기록을 따로 저장합니다. 하루별 막대는 최근 7일 동안 주간 사용률이
늘어난 양을 보여 줍니다. 기록을 시작하기 전의 사용량은 소급해서 채우지 않습니다.
5시간 한도는 같은 한도 구간에서 최소 10분의 기록이 필요하고, 주간 한도는
이번 주 한도가 시작된 지 12시간이 지나야 소진 시각을 예측합니다.

80%·90% 도달 알림은 서비스와 한도별로 구분합니다. 80% 이상 사용한 한도가
리셋되면 알림을 보내며, 리셋 알림은 설정에서 끌 수 있습니다.

개발용 첫 실행에서는 서비스 선택 창이 중앙에 열립니다. 한 서비스에서 로그아웃하면
남은 서비스의 저장된 로그인으로 사용량을 확인해 자동 전환합니다. 마지막 서비스까지
로그아웃하면 재시작해도 선택 창이 자동으로 열리지 않습니다. 미니 모드의 **로그인하기**
(세션 만료 시 **다시 로그인**)를 누르세요. 미니 모드를 껐다면 트레이에서 열 수 있습니다.

**Claude로 전환**과 **Codex로 전환**은 저장된 로그인을 먼저 확인합니다. **계정 변경**은
현재 서비스의 로그인만 다시 진행합니다. 새 계정으로 사용량을 조회한 뒤 인증 파일을 교체합니다.
계정을 바꿔도 사용량 기록은 서비스 단위로 유지됩니다.

인증 중에는 미니 모드 또는 트레이 우클릭 메뉴에서 **로그인 취소**를 누르세요.
Codex는 기본 브라우저 탭만 닫으면 위젯이 취소를 바로 감지할 수 없습니다.
취소하거나 새 계정 조회가 실패하면 이전 계정을 유지합니다. 시작할 때 일시적으로
연결할 수 없으면 자동으로 재시도하며, 계속 실패하면 미니 모드의 **조회 실패 · 다시 시도**를 누를 수 있습니다.

다른 서비스로 전환해도 기존 로그인은 유지됩니다. Codex 로그아웃은 위젯 전용
`codex-probe-01780` 폴더의 로컬 인증만 해제합니다. 이 폴더는 개발용 데이터
폴더 안에 있으며 인증 파일을 복사하거나 공유하면 안 됩니다.

### Windows x64 로컬 패키지 검증 (6-1·6-2)

`run_preview.py`로 만든 검증본은 인수 없이 실행해도 제목에 [검증용]이 붙습니다.
설치 식별자·바로가기·자동 시작·로그인·설정·사용량 기록은 `ClaudeUsageWidgetPreview`
전용입니다. 실사용과 개발용 폴더에서 인증 파일을 복사하지 마세요. 자동 업데이트는
꺼져 있습니다. 정식 빌드 진입점은 여전히 `run.py`입니다.

1. 위의 App Server ZIP 원본과 압축 해제한 EXE를 함께 `build/codex-probe-01780`에 둡니다.
   [같은 태그의 LICENSE](https://raw.githubusercontent.com/openai/codex/rust-v0.178.0/LICENSE)와
   [NOTICE](https://raw.githubusercontent.com/openai/codex/rust-v0.178.0/NOTICE)를
   `build/package-notices`에 원본 그대로 둡니다. 네 파일의 SHA-256이 모두 맞아야 빌드합니다.
2. 빌드 의존성과 WiX 5.0.2, 같은 버전의 UI 확장이 준비된 환경에서
   `python scripts/build_windows_preview.py`를 실행합니다. 다른 폴더에 있는 확장은
   `--extension` 뒤에 `WixToolset.UI.wixext.dll` 경로를 넘깁니다.
3. `build/preview-win`의 ZIP을 빈 폴더에 풀고 `ClaudeUsageWidget.exe`를 실행합니다.
   EXE 내부에 서버와 고지 파일이 포함됩니다. 검증용 MSI는 같은 폴더에 생성됩니다.
   실제 설치·제거는 별도의 Windows 환경에서 확인합니다.
4. 검증본에서만 `--check-codex`를 붙이면 창 없이 내장 서버를 한 번 조회합니다.
   종료 코드 10은 인증 필요, 0은 두 한도 조회 성공, 20은 서버 또는 조회 오류입니다.
   PowerShell에서는 `(Start-Process .\ClaudeUsageWidget.exe -ArgumentList '--check-codex' -Wait -PassThru).ExitCode`로 확인합니다.
5. 기본 브라우저에서 직접 로그인하고 사용량 표시, 종료 후 재실행, 기록 유지,
   네트워크 실패 표시와 복구, Chrome 설치 환경에서 Claude 전환을 확인합니다.
   PATH를 제한한 실행만으로 프로그램이 설치되지 않은 새 PC 확인을 대신할 수 없습니다.

## 5. 로컬에 저장되는 데이터

계정 자격 증명은 저장하지 않지만, 로그인 세션 쿠키와 설정값은 OS 표준 사용자 데이터
폴더에 저장됩니다 (`platformdirs` 기준):

| OS | 경로 |
| --- | --- |
| Windows | `%LOCALAPPDATA%\ClaudeUsageWidget\ClaudeUsageWidget\` |
| macOS | `~/Library/Application Support/ClaudeUsageWidget/` |
| Linux | `~/.local/share/ClaudeUsageWidget/` |

이 폴더 안 `session_state.json`(로그인 세션), `config.json`(갱신 주기/트레이 아이콘
스타일 등), `usage_history.sqlite3`(소진 예측·하루별 사용량에 쓰는 사용량 기록, 8일
보관), `update.log`(업데이트 확인·적용이 실패했을 때만 생기는 기록, 최근 200줄)는 저장소 바깥, PC별 로컬 파일이라 git으로 옮겨지지 않습니다. 새 PC에서는
그냥 4번처럼 다시 로그인하면 됩니다.

## 6. 기획/진행 메모 (`notes/`)

`notes/ai-usage-widget-plan.md`(이 프로젝트의 기획/진행 메모)는 공개 저장소에 올릴
내용이 아니라서, `usage_widget` 저장소 안에 있지만 **별도의 private GitHub 저장소로
독립적으로 관리**됩니다 (`notes/` 자체가 자기만의 `.git`을 가진 중첩 저장소이고,
바깥쪽 `usage_widget` 저장소의 `.gitignore`가 `notes/`를 통째로 무시합니다).

그래서 `usage_widget`을 클론하는 것과는 별개로, `notes/`는 따로 클론해야 합니다:

```bash
cd ai-usage-widget              # usage_widget 저장소 루트
git clone <notes 저장소 URL> notes
```

이후로는 `notes/` 폴더 안에서 평소처럼 `git add`/`commit`/`push`/`pull`을 쓰면 됩니다 —
바깥쪽 `usage_widget` 저장소와는 완전히 독립된 별개의 히스토리입니다.

## 7. 웹 UI(팝업) 수정 시 팁

팝업 화면은 세 파일입니다. `usage_widget/assets/web/usage.html`은 사용량 팝업으로,
사용량·설정·로그인 안내 화면 3개와 계정 메뉴가 한 파일에 있습니다.
`splash.html`은 시작 로딩 화면, `strip.html`은 Windows에서 작업표시줄 위에 늘 떠 있는
미니 모드 창입니다. 미니 모드가 켜져 있는 동안 Windows 트레이 아이콘은 로고만 보여 줍니다. pywebview 창 없이 **브라우저에서 그냥 파일을
직접 열어도** 레이아웃/스타일은 바로 확인할 수 있습니다 (단, `window.pywebview.api`
호출 부분은 당연히 동작하지 않으므로 데이터는 안 채워집니다). 레이아웃/색상만
빠르게 확인할 때 유용합니다.

화면 동작(화면 전환, 저장 실패 표시, 창 높이 맞춤 등)은 `tests/test_usage_page.py`,
`tests/test_settings_page.py`, `tests/test_splash_page.py`, `tests/test_strip_page.py`처럼 가짜
`window.pywebview.api`를 페이지보다 먼저 넣어 Playwright로 띄우는 화면 테스트로
확인합니다. 화면을 고치면 이 테스트를 같이 고치거나 추가하세요.

전체 동작(파이썬 ↔ JS 연결 포함)을 확인하려면 4번처럼 앱을 실제로 띄워서 트레이
아이콘을 클릭해봐야 합니다.

## 8. 자동 테스트

동시성/락/설정 저장처럼 눈으로 보기 어려운 로직 위주로 `tests/`에 pytest
테스트가 있습니다 (`main` 브랜치에 푸시하거나 PR을 올리면 GitHub Actions가
Windows/macOS 양쪽에서 자동으로 돌립니다 — `.github/workflows/test.yml`).

```bash
pip install -e ".[test]"
pytest tests/ -v
```

실제 Chrome과 claude.ai 대신 가짜(fake) 객체로 대체해서 돌아가므로 빠르고(수 초),
로그인 세션이나 인터넷 연결 없이도 실행됩니다. 단 화면 테스트(`test_*_page.py`)는
Playwright의 번들 Chromium으로 HTML을 띄우므로 3번의 `playwright install chromium`이
되어 있어야 합니다. 동시성 관련
코드(`fetcher.py`, `auth.py`, `webui.py`의 락/싱글턴 로직, `config.py`의
저장 방식)를 고칠 때는 관련 테스트를 꼭 같이 돌려보고, 새로운 버그를
고쳤다면 그 버그가 재발하지 않는지 지켜주는 테스트도 하나 추가하는 걸
권장합니다.

## 9. 패키징까지 해보고 싶다면

[README.md의 "배포용 실행 파일 직접 빌드하기"](README.md#-개발자용) 섹션을 참고하세요.

## 10. 일상적인 git 작업 흐름 (여러 PC 오갈 때)

이 폴더 안에는 **완전히 독립된 git 저장소가 2개** 있다는 걸 항상 기억하세요:

| 저장소 | 위치 | 성격 |
| --- | --- | --- |
| `ai-usage-widget` | 프로젝트 루트 (`usage_widget/`) | 공개, 코드/README 등 |
| `ai-usage-widget-notes` | `notes/` 하위 폴더 | 비공개, 기획 메모(`ai-usage-widget-plan.md`) |

`notes/`는 바깥쪽 저장소가 완전히 무시(`.gitignore`)하고 있어서, 코드 쪽에서
`git add -A`/`git commit`을 해도 `notes/` 안의 변경사항은 전혀 영향을 안 받습니다.
**즉, 코드를 커밋하는 것과 메모를 커밋하는 건 완전히 별개의 작업**이고, 각자 자기
폴더 안에서 명령을 실행해야 합니다.

### 작업 시작할 때 (PC를 바꿔서 앉았을 때)

```bash
git pull                 # 프로젝트 루트에서 — 코드 최신화
cd notes && git pull && cd ..   # 메모도 최신화
```

두 개 다 받아야 다른 PC에서 마지막으로 고친 내용을 놓치지 않습니다.

### 작업 끝내고 PC를 옮길 때

코드를 고쳤다면:

```bash
git add -A
git commit -m "무엇을 왜 고쳤는지"
git push
```

`notes/ai-usage-widget-plan.md`를 고쳤다면 (별도로):

```bash
cd notes
git add -A
git commit -m "무엇을 업데이트했는지"
git push
cd ..
```

둘 다 고쳤다면 두 저장소 모두 커밋·푸시해야, 다음에 다른 PC에서 앉았을 때 위
"작업 시작할 때" 단계에서 전부 받아집니다.

### 팁

- 혼자 쓰는 저장소라 브랜치/PR 없이 그냥 `main`에 바로 커밋해도 무방합니다.
- 뭘 커밋하려는지 헷갈리면 `git status`를 먼저 찍어보세요 — 코드 쪽 저장소에서
  찍으면 `notes/`는 아예 안 보이는 게 정상입니다(무시되고 있으니까).
- `.venv/`, 로그인 세션(`session_state.json`), 설정(`config.json`)은 애초에
  저장소 안에 없거나 `.gitignore`로 막혀 있어서 신경 쓸 필요 없습니다 (5번 참고).

## 자주 막히는 지점

- **로그인 창에서 계속 "사람인지 확인" 챌린지가 반복됨**: Google Chrome이 설치돼
  있는지, Playwright가 번들 Chromium이 아니라 실제 Chrome을 쓰고 있는지 확인하세요
  (`usage_widget/auth.py`의 `channel="chrome"`).
- **팝업이 하나도 안 뜨고 조용히 실패함**: 콘솔에 찍히는 에러를 먼저 확인하세요 —
  `python -m usage_widget.main`을 터미널에서 직접 실행하면(트레이로 안 내려가고)
  스택 트레이스가 그대로 보입니다.
- **Windows 10에서 팝업 모서리가 각지게 보임**: 반투명 유리 창(아크릴)일 때는
  일부러 각지게 둡니다 — 둥글게 잘라 내면 모서리 바깥에 네모난 흐림 자국이 남기
  때문입니다(`webui.py`의 `_glass_mode`). Windows 11은 OS가 둥근 모서리를 그려 줍니다.
