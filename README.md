<div align="center">

# AI Usage Widget

**Claude·Codex 사용량 한도(세션 / 주간)를, 창을 열어보지 않고도 작업표시줄·메뉴바 한 번의 시선으로**

[![Latest Release](https://img.shields.io/github/v/release/KimGiJeong1101/ai-usage-widget?label=release&color=4a9eff&style=flat-square)](https://github.com/KimGiJeong1101/ai-usage-widget/releases/latest)
[![Build](https://img.shields.io/github/actions/workflow/status/KimGiJeong1101/ai-usage-widget/release.yml?label=build&style=flat-square)](https://github.com/KimGiJeong1101/ai-usage-widget/actions/workflows/release.yml)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS-6e6e6e?style=flat-square)](#-다운로드)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)](pyproject.toml)

<br>

<img src="docs/screenshot.png" width="420" alt="AI Usage Widget 사용량 팝업">

</div>

<br>

<p align="center">
  <a href="#-특징">특징</a> •
  <a href="#-미리보기">미리보기</a> •
  <a href="#-다운로드">다운로드</a> •
  <a href="#사용법">사용법</a> •
  <a href="#-기술-스택">기술 스택</a> •
  <a href="#-아키텍처">아키텍처</a> •
  <a href="#-개발자용">개발자용</a> •
  <a href="#참고">참고</a>
</p>

<p align="center">
  <sub>한국어 · <a href="README.en.md">English</a></sub>
</p>

<br>

> [!WARNING]
> **비공식 도구입니다.** Anthropic·OpenAI와 관계없는 개인 프로젝트이고, 두 회사가 허용하거나 보증한 프로그램이 아닙니다.
>
> 이 위젯은 로그인해 둔 Chrome을 화면 없이 띄워, 정해 둔 주기마다 claude.ai 웹 앱이 내부적으로 쓰는 공개되지 않은 주소에서 사용량을 자동으로 가져옵니다.
> Anthropic [소비자 약관](https://www.anthropic.com/legal/consumer-terms)은 API 키를 쓰거나 Anthropic이 명시적으로 허용한 경우가 아니면
> 봇·스크립트 같은 자동화된 방식으로 서비스에 접속하는 것을 금지하므로, 이 방식은 그 조항에 해당할 수 있습니다.
>
> - 약관 위반의 책임은 계정 주인에게 있어, 사용 중에 계정이 제한될 수 있습니다. 이 점을 이해한 뒤 사용해 주세요.
> - 로그인 쿠키는 내 PC에만 저장되고, claude.ai 말고는 어디로도 보내지 않습니다.
> - Anthropic이 주소나 정책을 바꾸면 예고 없이 작동을 멈출 수 있습니다.
>
> Codex 사용량은 OpenAI가 공개한 Codex App Server로 가져옵니다. Windows 빌드에 함께 들어 있고, 로그인은 기본 브라우저의 ChatGPT 로그인을 씁니다.
> 인증 정보는 내 PC의 위젯 데이터 폴더에 저장됩니다.

## ✨ 특징

<table>
<tr>
<td width="33%" valign="top">

### 📊 늘 보이는 사용량
Windows는 작업표시줄 바로 위에 작은 미니 모드 창이 떠 있습니다. 세션·주간마다 큰 퍼센트 숫자와 막대, 리셋까지 남은 시간을 보여 줍니다. 끌어서 옮길 수 있고, 창의 ×나 팝업의 미니 모드 버튼으로 끄고 켭니다. 미니 모드를 끄면 트레이 아이콘이 사용량을 보여 줍니다. macOS는 메뉴바 아이콘에 세션(5시간) 사용량이 표시됩니다. 세션·주간 %는 트레이 툴팁에도 나옵니다. 클릭 한 번으로 세션 / 주간 / 모델별 한도(예: Fable)까지 전부 보여주는 상세 팝업, 한도가 80%·90%에 닿으면 알림도 띄워줍니다.

</td>
<td width="33%" valign="top">

### 📈 소진 예측 · 이번 주 사용량
세션과 주간 한도마다 "이 속도면 몇 시쯤 한도에 닿는지"(안 닿으면 리셋 때 몇 %일지)와, 5시간 세션을 꽉 채워 몇 번 더 쓸 수 있는지, 이번 주 하루별 사용량 막대를 보여줍니다. 앱이 켜져 있는 동안 쌓인 기록으로 계산하고, 기록이 모자라면 가짜 값 대신 "모으는 중"이라고 알려줘요.

</td>
<td width="33%" valign="top">

### 🔔 한도 리셋 알림
80% 이상 썼던 한도가 리셋되면 "다시 쓸 수 있어요" 알림을 띄웁니다. 설정에서 끌 수 있어요.

</td>
</tr>
<tr>
<td width="33%" valign="top">

### 🗂️ 한 창에 모두
설정은 팝업 아래 톱니로, 계정은 제목 아래 이메일로 같은 창 안에서 엽니다. 창을 여러 개 띄울 필요가 없어요.

</td>
<td width="33%" valign="top">

### 📌 팝업 고정
기본은 다른 곳을 클릭하거나 마우스가 벗어나면 자동으로 닫히고, 고정 버튼 하나로 계속 띄워둘 수 있습니다. 고정하면 닫기 버튼이 나타나요.

</td>
<td width="33%" valign="top">

### 💧 반투명 유리 창
Windows 10 이상에서는 창 뒤가 흐리게 비치는 유리 창으로 뜹니다. 진하기는 설정의 투명도로 조절하고, 글자는 늘 또렷해요.

</td>
</tr>
<tr>
<td width="33%" valign="top">

### 🎨 트레이 아이콘 5종
도넛 게이지 / 배터리 / 막대 / 숫자 / 이중 막대(세션+주간 동시 표시) 중 취향대로. 설정에서 바로 바꿀 수 있어요. Windows는 미니 모드가 켜져 있는 동안 트레이에 앱 로고만 둡니다.

</td>
<td width="33%" valign="top">

### 🔑 계정 관리
팝업 제목 아래 이메일을 누르면 계정 정보와 서비스 전환(Windows) · 계정 변경 · 로그아웃 메뉴가 열립니다(로그아웃 중엔 추적을 완전히 멈춤).

</td>
<td width="33%" valign="top">

### 🚀 자동 시작
PC를 켤 때 자동으로 실행할지 여부를 설정에서 켜고 끌 수 있습니다 (Windows).

</td>
</tr>
<tr>
<td width="33%" valign="top">

### 🔐 최초 1회 로그인
이후엔 세션이 자동으로 유지돼서, 재부팅해도 다시 로그인할 필요가 없습니다.

</td>
<td width="33%" valign="top">

### ⬆️ 업데이트 확인
우클릭 메뉴에 항상 현재 버전이 표시되고, 클릭 한 번으로 바로 확인할 수 있습니다. 새 버전이 있으면 Windows는 그 자리에서 바로 적용까지. 실패하면 어느 단계에서 왜 막혔는지 알려 주고 기록을 남깁니다.

</td>
<td width="33%" valign="top">

### 💻🍎 크로스플랫폼
하나의 코드베이스로 Windows / macOS 빌드를 모두 제공합니다.

</td>
</tr>
<tr>
<td width="33%" valign="top">

### 🌐 다국어 지원
한국어 / English / 日本語 / 中文(简体) 4개 언어를 지원합니다. 설정에서 바로 바꿀 수 있고, 트레이 메뉴에는 즉시 반영돼요.

</td>
<td width="33%" valign="top">

### 🔒 중복 실행 방지
이미 실행 중이면 자동으로 감지해서 안내 후 조용히 종료합니다. 트레이 아이콘이 여러 개 뜨는 일이 없어요.

</td>
<td width="33%" valign="top">

### 🔄 즉시 새로고침 · 크기 조절
팝업 아래 "새로고침"으로 바로 최신 값을 가져오고, 자동 갱신 결과도 열린 팝업에 바로 반영됩니다. 오른쪽 아래 손잡이로 크기도 바꿀 수 있어요.

</td>
</tr>
</table>

<br>

## 🖼️ 미리보기

<div align="center">

<table>
<tr>
<td align="center" width="50%">
<img src="docs/screenshot.png" width="300" alt="사용량 팝업"><br>
<sub>사용량 팝업 — 트레이 아이콘 근처에 뜨고, 📌로 고정하지 않으면 다른 곳을 클릭하거나 마우스가 벗어날 때 자동으로 닫힙니다</sub>
</td>
<td align="center" width="50%">
<img src="docs/screenshot-dark.png" width="300" alt="다크 테마 사용량 팝업"><br>
<sub>다크 테마 — Windows 10 이상에서는 창 뒤가 흐리게 비치는 유리 창입니다</sub>
</td>
</tr>
</table>

<br>

<table>
<tr>
<td align="center" width="50%">
<img src="docs/screenshot-settings.png" width="260" alt="설정 화면"><br>
<sub>설정 — 팝업 아래 톱니로 같은 창에서 엽니다. 언어 / 테마 / 트레이 아이콘 / (Windows) 투명도 / 자동갱신 주기 / (Windows) 자동 실행 / 한도 리셋 알림. 맨 아래에 현재 버전과 GitHub 링크</sub>
</td>
<td align="center" width="50%">
<img src="docs/screenshot-account.png" width="260" alt="계정 메뉴"><br>
<sub>계정 — 제목 아래 이메일을 누르면 계정 정보와 서비스 전환 / 계정 변경 / 로그아웃 메뉴</sub>
</td>
</tr>
</table>

<br>

<img src="docs/screenshot-strip.png" width="300" alt="미니 모드 창"><br>
<sub>(Windows) 미니 모드 — 작업표시줄 바로 위에 떠서 세션·주간 사용량과 리셋까지 남은 시간을 보여 줍니다</sub>

<br><br>

<img src="docs/screenshot-splash.png" width="220" alt="시작 로딩 화면"><br>
<sub>실행 직후 잠깐 뜨는 로딩 화면 — 사라지면서 트레이 알림으로 한 번 더 확인해줍니다</sub>

</div>

<br>

## 📥 다운로드

Python 설치 없이 바로 쓸 수 있는 빌드입니다. 아래 링크는 항상 **최신 릴리즈**를 가리킵니다.

<div align="center">

| OS | 형식 | 다운로드 |
| :---: | :---: | :---: |
| 💻 Windows | 설치형 (.msi, 시작 메뉴·바탕화면 바로가기 생성) | **[다운로드](https://github.com/KimGiJeong1101/ai-usage-widget/releases/latest/download/AIUsageWidget.msi)** |
| 💻 Windows | 포터블 (.zip) | **[다운로드](https://github.com/KimGiJeong1101/ai-usage-widget/releases/latest/download/AIUsageWidget-win.zip)** |
| 🍎 macOS (Apple Silicon) | 디스크 이미지 (.dmg) | **[다운로드](https://github.com/KimGiJeong1101/ai-usage-widget/releases/latest/download/AIUsageWidget-mac.dmg)** |
| 🍎 macOS (Apple Silicon) | 앱 번들 (.zip) | **[다운로드](https://github.com/KimGiJeong1101/ai-usage-widget/releases/latest/download/AIUsageWidget-mac.zip)** |

</div>

> [!WARNING]
> **macOS 빌드는 아직 실제 Mac에서 동작 검증이 안 됐고, 현재 Apple Silicon(M1 이상) 전용입니다.** GitHub Actions의 `macos-latest` 러너가 arm64라 빌드 자체가 그렇게 나옵니다 — Intel Mac에서는 아키텍처가 안 맞아 실행 자체가 안 됩니다. macOS에서 문제를 겪으셨다면 이슈로 알려주세요.

> [!IMPORTANT]
> **Claude 로그인에는 Google Chrome이 필요합니다.** 서비스 선택 화면에서 **Claude로 로그인**을 누르면 설치된 Chrome이 열립니다.

<details>
<summary><b>실행 시 경고가 뜬다면?</b></summary>
<br>

코드 서명이 안 된 빌드라 아래 경고가 뜰 수 있습니다 — 정상입니다.

- **Windows**: SmartScreen이 "알 수 없는 게시자"라고 뜨면 → **추가 정보** → **실행**
- **macOS**: "확인되지 않은 개발자" 경고가 뜨면 → 파일 우클릭 → **열기**

</details>

<br>

## 사용법

저장된 로그인이 없으면 서비스 선택 화면이 열립니다. **Claude로 로그인** 또는 **Codex로 로그인**을 선택하세요.
Codex를 고르면 기본 브라우저에서 ChatGPT 로그인이 열립니다. Codex는 Windows만 지원하고, macOS는 준비 중입니다.
창을 닫아도 트레이 아이콘을 눌러 다시 열 수 있습니다.
로그인한 뒤에는 저장된 세션으로 사용량을 조회합니다.

<img src="docs/screenshot-services.png" width="300" alt="Claude 로그인과 Codex 로그인 버튼이 있는 서비스 선택 화면">

| 동작 | 결과 |
| --- | --- |
| (Windows) 미니 모드 창 클릭 | 좌클릭과 같이 사용량 팝업을 엽니다. 창을 끌면 잠깐 다른 자리로 옮길 수 있고, 끄고 다시 켜면 트레이 바로 위 처음 자리에 뜹니다. 마우스를 올리면 나오는 ×로 미니 모드를 끕니다 |
| 좌클릭 | 사용량 팝업: 세션/주간 사용량 %, 리셋 시간, 소진 예측, 이번 주 하루별 사용량 (트레이 아이콘 근처에 뜨고, 다른 곳을 클릭하거나 마우스가 벗어나면 자동으로 닫힘) |
| (Windows) 팝업의 미니 모드 버튼 | 미니 모드를 켜고 끕니다. 켜져 있으면 파란색 |
| 팝업의 📌 | 팝업 고정(안 닫히게). 고정하면 닫기 버튼이 나타남 |
| 팝업 아래 "새로고침" | 즉시 새로고침. 갱신에 실패하면 "다시 시도" 버튼으로 바뀜 |
| 팝업 아래 톱니 | 같은 창에서 설정 화면 열기. 설정 화면은 바깥을 눌러도 닫히지 않음 |
| 팝업 제목 아래 이메일 | 계정 정보(이름, 이메일, 조직)와 (Windows) 다른 서비스로 전환 / 계정 변경 / 로그아웃 메뉴. 계정 변경은 Windows에서는 지금 서비스에 다시 로그인하고, macOS에서는 서비스 선택 화면이 열립니다(서비스를 고르기 전까지는 지금 로그인이 유지됨) |
| 팝업 오른쪽 아래 손잡이 | 드래그해서 팝업 크기 조절 |
| 우클릭 → 열기 | 좌클릭과 동일하게 사용량 팝업을 엽니다. 로그아웃 상태면 로그인 안내 화면이 보입니다 |
| 우클릭 → 설정 | 사용량 팝업을 설정 화면으로 엽니다: 언어, 테마, 트레이 아이콘 스타일(Windows는 미니 모드를 껐을 때 보임), (Windows) 투명도, 자동갱신 주기(10초~60분 중 선택 또는 초 단위 직접 입력), (Windows) PC 시작 시 자동 실행, 한도 리셋 알림 |
| (Windows) 우클릭 → 미니 모드 | 작업표시줄 위 미니 모드 창을 켜고 끕니다 |
| 우클릭 → 현재 버전: vX.Y.Z | 클릭하면 그 자리에서 업데이트를 확인 — 최신이면 알림, 새 버전이 있으면 Windows는 바로 적용, 그 외에는 다운로드 페이지로 이동 |
| 우클릭 → 종료 | 위젯 완전히 종료 |

### 업데이트가 안 될 때

회사 PC처럼 보안 프로그램이 있으면 업데이트 확인이나 자동 업데이트가 막힐 수 있습니다.
업데이트는 브라우저처럼 Windows 인증서 저장소(macOS는 키체인)를 믿으므로, 보안 프로그램이 HTTPS를 검사하더라도
브라우저에서 GitHub가 열리는 PC라면 대개 그대로 됩니다.
실패하면 어느 단계에서 막혔는지와 짐작되는 원인(인증서 검사, 방화벽·프록시, 백신)을 알림으로 알려 주고,
자동 업데이트가 실패하면 다운로드 페이지를 열어 줍니다. 거기서 zip을 받아 exe를 바꿔 넣으면 됩니다.

운영체제 인증서 저장소를 쓰는 건 v0.5.3부터입니다. v0.5.2 이하에서 인증서 오류로 업데이트가 막혔다면
자동 업데이트도 옛 방식으로 받아서 계속 막히니, v0.5.3 이상을 한 번만 직접 받아 바꿔 넣어 주세요.

실패할 때마다 아래 파일에 한 줄씩 기록이 남습니다(최근 200줄). 문제를 알릴 때 이 파일을 같이 보내 주세요.

- Windows: `%LOCALAPPDATA%\ClaudeUsageWidget\ClaudeUsageWidget\update.log`
- macOS: `~/Library/Application Support/ClaudeUsageWidget/update.log`

사용량 갱신이 실패한 기록은 같은 폴더의 `error.log`에 남습니다(v0.6.4부터, 최근 200줄).
받아 온 사용량을 팝업·미니 모드 화면에 반영하지 못한 경우도 함께 남습니다(v0.6.5부터).
같은 이유로 계속 실패하면 처음 한 번만 적고, 다시 성공하면 `recovered` 줄을 남깁니다.
사용량이 멈춰 보이면 이 파일도 같이 보내 주세요.

<br>

## 🔧 기술 스택

| 영역 | 사용 기술 |
| --- | --- |
| 언어 | Python 3.10+ |
| 트레이 아이콘 | [`pystray`](https://github.com/moses-palmer/pystray) + [Pillow](https://python-pillow.org)로 그때그때 렌더링 |
| 팝업 UI | [`pywebview`](https://pywebview.flowrl.com/) — OS 내장 웹뷰(WebView2 / WKWebView) 위에 순수 HTML/CSS/JS |
| 사용량 조회 · 로그인 | [Playwright](https://playwright.dev)의 headless 브라우저 컨텍스트 (실제 Chrome 채널 사용) |
| 업데이트 확인 · 다운로드 | [`httpx`](https://www.python-httpx.org) + [`truststore`](https://github.com/sethmlarson/truststore) (운영체제 인증서 저장소로 HTTPS 검증) |
| 패키징 | [PyInstaller](https://pyinstaller.org) (onefile) |
| Windows 설치형 | [WiX Toolset](https://wixtoolset.org) v5 |
| CI/CD | GitHub Actions (`windows-latest` + `macos-latest` 자동 빌드 → GitHub Releases) |
| 폰트 | [Pretendard](https://github.com/orioncactus/pretendard) (SIL OFL 1.1, 번들 포함) |

<br>

## 🏗️ 아키텍처

```mermaid
flowchart TB
    subgraph Proc["AIUsageWidget.exe (하나의 파이썬 프로세스)"]
        Splash["시작 로딩 화면\n(pywebview)"]
        Tray["트레이 아이콘\n(pystray)"]
        Strip["(Windows) 미니 모드\n(pywebview)"]
        Refresh["백그라운드 갱신 스레드\n(N초마다)"]
        UpdateLoop["업데이트 확인 스레드\n(6시간마다)"]
        Popups["사용량 팝업\n사용량 · 설정 · 계정 화면\n(pywebview)"]
    end

    subgraph LocalData["로컬 사용자 데이터 폴더"]
        Config[("config.json\n설정값")]
        Session[("session_state.json\n로그인 세션 쿠키")]
        History[("usage_history.sqlite3\n사용량 기록 (8일)")]
    end

    subgraph External["외부"]
        Chrome["실제 Chrome\n(최초 로그인 전용)"]
        ClaudeAPI["claude.ai 비공식 API\n(Cloudflare 방어 우회:\nheadless Playwright)"]
        GitHub["GitHub Releases API"]
    end

    Splash -- "로그인 확인 + 첫 조회 끝나면" --> Tray
    Tray -- "좌/우클릭" --> Popups
    Popups <--> Config
    Refresh -- "세션 만료 시에만" --> Chrome
    Chrome --> Session
    Session --> Refresh
    Refresh -- "headless 브라우저 컨텍스트" --> ClaudeAPI
    Refresh --> Tray
    Refresh --> Strip
    Strip -- "클릭" --> Popups
    Refresh -- "받을 때마다 기록" --> History
    History -- "예측 · 하루별 사용량" --> Popups
    UpdateLoop --> GitHub
    UpdateLoop -- "새 버전 발견" --> Tray
```

- **claude.ai에는 공식 API가 없어서**, headless Playwright 컨텍스트로 claude.ai가 내부적으로
  쓰는 비공식 엔드포인트를 그대로 호출합니다. 실제 브라우저 창(Chrome)은 최초 로그인
  때만 뜨고, 그때 저장된 세션 쿠키로 이후 갱신을 처리합니다.
- **별도 서버가 없습니다** — 설정/세션은 전부 로컬 파일, 업데이트 확인은 GitHub
  Releases API를 직접 호출합니다.
- 트레이 아이콘·백그라운드 스레드들·팝업 창들은 전부 **같은 프로세스 안의 스레드**이고,
  pywebview 창들끼리는 `webui.py`의 js_api 브릿지를 통해 파이썬과 통신합니다.

<br>

## 🛠️ 개발자용

<details>
<summary><b>동작 방식 (자세히 보기)</b></summary>
<br>

**핵심 로직 뜯어보기 — 자동 업데이트가 실제로 재시작하는 순서**

이 프로젝트에서 가장 복잡한 부분(세 차례 버그를 거쳐 지금 형태가 된)만 흐름도로 정리했습니다.

```mermaid
flowchart TD
    A["우클릭 → 지금 업데이트"] --> B["최신 zip 다운로드,\n새 exe를 옆에 스테이징"]
    B --> C["relaunch 배치 파일 작성\n(PYINSTALLER_RESET_ENVIRONMENT=1로\ncmd.exe를 detached 실행)"]
    C --> D["이 프로세스 stop() + 완전 종료"]
    D --> E["cmd.exe가 이 프로세스의\nPID 종료를 대기"]
    E --> F["새 exe 파일을\n원래 경로로 이동"]
    F --> G["새 exe 실행"]
    G --> H["timeout 2초\n(새 exe 부트로더가 부모 정보를\n조회할 시간을 벌어줌)"]
    H --> I["배치 파일 자기 자신 삭제"]
```

실행 중인 프로세스가 스스로를 새 exe로 바꿔치기하고 곧장 재실행하는 방식은 PyInstaller
6.9+ 부트로더의 보안 검증에 걸려서, 아예 무관한 cmd.exe를 부모로 끼워 우회한 것과
(D→E), 자식 프로세스가 부모의 환경변수를 물려받지 않게 한 것(C), 부모가 너무 빨리
사라지지 않게 한 것(H) — 이 세 가지가 각각 실사용 중 발견된 서로 다른 크래시의
수정 사항입니다. 아래 항목들에서 더 자세히 설명합니다.

- claude.ai는 이 사용량 정보를 가져올 수 있는 공식 공개 API를 제공하지 않습니다.
- 그래서 이 프로젝트는 claude.ai 웹 앱이 내부적으로 호출하는 비공식 엔드포인트
  (`/api/organizations/{org_id}/usage`)를 그대로 재현해서 사용합니다.
  **claude.ai의 UI/내부 구현이 바뀌면 언제든 동작하지 않을 수 있습니다.**
- Claude 로그인을 선택하면 Chrome을 열고, 그때 저장한 세션
  쿠키로 이후 주기적인 갱신을 처리합니다. 계정 자격 증명은 저장하지 않으며,
  세션 쿠키는 로컬 사용자 데이터 폴더(OS별 표준 경로)에만 저장됩니다.
- claude.ai는 Cloudflare 봇 방어가 걸려 있어 일반 HTTP 클라이언트(`httpx` 등)로는
  요청이 막힙니다. 이 프로젝트는 Playwright의 headless 브라우저 컨텍스트를 통해
  요청을 보내는 방식으로 이를 우회합니다 (페이지 전체를 렌더링하지는 않음).
- "로그아웃"은 단순히 세션을 지우는 것이 아니라, 사용자가 다시 로그인하기 전까지
  백그라운드 새로고침/자동 재로그인 시도를 완전히 멈추는 일시정지 상태입니다.
- Windows 자동 시작은 관리자 권한 없이 `HKEY_CURRENT_USER` 레지스트리의
  Run 키에 등록하는 방식으로 동작합니다.
- 팝업 UI는 [`pywebview`](https://pywebview.flowrl.com/)로 구현되어 있습니다 — 각 팝업 창
  안에 OS 내장 웹뷰(Windows는 WebView2, macOS는 WKWebView)를 띄우고 그 위에
  HTML/CSS/JS로 그리는 방식이며, 트레이/로그인/설정/자동 시작 같은 기능 로직은 그대로
  파이썬입니다. 설정과 계정은 창을 따로 띄우지 않고 사용량 팝업 안의 화면(설정)과
  메뉴(계정)로 들어 있습니다.
- Windows 10 이상에서는 창 바탕을 투명하게 만들고 `SetWindowCompositionAttribute`로
  아크릴 흐림을 켜서, 창 뒤가 흐리게 비치는 유리 창으로 띄웁니다. 아크릴은 창을 둥글게
  잘라내는 `SetWindowRgn`과 같이 쓰면 모서리 바깥에 네모난 흐림 자국이 남아서,
  Windows 10은 모서리를 각지게 두고 Windows 11은 OS가 그려 주는 둥근 모서리를 씁니다.
  유리를 못 쓰는 환경(macOS, 오래된 Windows)은 예전처럼 불투명한 창에 `SetWindowRgn`
  둥근 모서리입니다.
- 프레임 없는 창이라 OS 리사이즈 테두리가 없어서, 팝업 크기 조절은 오른쪽 아래 손잡이를
  드래그한 만큼 파이썬 쪽에서 직접 `window.resize()`를 호출하는 방식으로 구현했습니다.
- 투명도 설정은 유리 창에서는 바탕의 진하기로 쓰입니다(글자는 그대로 또렷함). 창 전체를
  반투명하게 하는 `WS_EX_LAYERED`를 같이 걸면 아크릴 흐림이 꺼지기 때문입니다. 유리를
  못 쓰는 Windows에서는 예전처럼 `WS_EX_LAYERED` + `SetLayeredWindowAttributes`로 창
  전체(텍스트 포함)를 반투명하게 합니다.
- 소진 예측과 하루별 사용량은 사용량을 받을 때마다 로컬 SQLite 파일
  (`usage_history.sqlite3`, 8일 보관)에 쌓은 기록으로 계산합니다. 예측은 한도가 최근
  속도(세션은 최근 60분, 주간은 이번 주 시작부터의 평균)를 그대로 이어 갔을 때 100%에 닿는
  시각이고, 리셋 전에 안 닿으면 리셋 때의 예상 퍼센트를 보여줍니다. 주간을 평균으로 재는
  건 밤에 PC를 꺼 둔 날 아침의 짧은 기록만 보고 "내일 한도 도달"로 잘못 예측하지 않기
  위해서입니다. 세션은 기록이 10분 치보다 적을 때, 주간은 이번 주가 시작되고 12시간이
  지나기 전에 "재는 중"으로 둡니다. "세션 몇 번 더"는 세션이 10%p 이상 오른 지난 세션들 동안
  주간이 오른 양의 비율로 계산하고(모델 구분 없는 평균), 그런 세션이 3번 쌓이기 전에는
  보여주지 않습니다. 한도 리셋 알림은 직전 값이 80% 이상이던 한도가 20%p 이상 떨어졌을 때(리셋된
  것으로 보고) 띄웁니다.
- 새 버전 확인은 GitHub Releases API로 현재 버전과 최신 태그를 비교하는 방식이라
  별도 업데이트 서버가 필요 없습니다. 트레이 메뉴의 "현재 버전" 항목은 항상 떠 있고,
  클릭하면 그 자리에서 즉시 확인합니다 (최신이면 알림만, 새 버전이 있으면 바로
  업데이트로 이어짐) — 백그라운드에서도 일정 주기로 같은 확인을 돌려서 알림을 띄웁니다.
- Windows에서 "지금 업데이트"를 누르면, 최신 포터블 zip을 내려받아 옆에 스테이징해두고
  **detached cmd.exe 헬퍼**를 하나 띄웁니다. 이 헬퍼가 (1) 지금 이 프로세스가 완전히
  종료될 때까지 기다렸다가 (2) 그제서야 새 파일을 원래 경로로 옮기고 (3) 실행합니다.
  실행 중인 프로세스가 스스로를 새 exe로 바꿔치기하고 곧장 재실행하는 방식은
  PyInstaller 6.9+ 부트로더의 보안 검증("자기 자신과 같은 실행 파일에 의해 spawn된
  것처럼 보이면 그 부모가 실제로 그 파일을 그대로 실행 중인지 확인")에 걸려서 재시작이
  실패했던 걸 이렇게 우회했습니다. 이 과정에서 두 가지를 더 맞춰야 했는데, 자식
  프로세스가 부모의 환경변수(부트로더 내부 기록 포함)를 그대로 물려받지 않도록
  `PYINSTALLER_RESET_ENVIRONMENT=1`을 심어줘야 했고, 헬퍼가 새 exe를 띄우자마자
  바로 종료해버리면 그 exe의 부트로더가 "부모가 누구인지" 조회하는 시점에 이미 부모가
  사라져 있어서 짧은 대기 시간도 넣어야 했습니다. macOS는 `.app` 번들 구조상 같은
  방식이 안 통해서 아직 다운로드 페이지 안내로만 동작합니다.
- 릴리즈에는 `AIUsageWidget-win.zip`처럼 고정된 이름(자동 업데이트/README
  다운로드 링크가 항상 최신을 가리키게 하는 이름)과, 사람이 알아보기
  쉽게 버전이 붙은 사본(`AIUsageWidget-0.6.1-win.zip`)이 같이 올라갑니다. 후자는
  [Releases 페이지](https://github.com/KimGiJeong1101/ai-usage-widget/releases)에서만
  볼 수 있습니다. v0.6.1에서 고정 이름이 `ClaudeUsageWidget-`에서 `AIUsageWidget-`으로
  바뀌었고, v0.6.0 이하의 자동 업데이트를 위해 같은 파일을 `ClaudeUsageWidget-win.zip`으로도
  계속 올립니다.
- 실행하면 로그인 확인/첫 사용량 조회가 끝나기 전까지 트레이 아이콘 자체가 아직
  존재하지 않아 화면에 아무것도 안 뜨는 구간이 있었는데, 그 몇 초 동안 보여줄 작은
  로딩 화면을 추가했습니다. 이 확인/조회를 백그라운드 스레드로 옮기고 pywebview의
  이벤트 루프를 먼저 띄워서 로딩 화면이 실제로 그려지게 한 뒤, 준비가 끝나면 그 화면을
  닫고 트레이 아이콘을 띄우는 순서로 동작합니다. 로딩 화면 제목은 서비스와 관계없이
  **AI Usage Widget**입니다.
- 언어(한국어/English/日本語/中文(简体))는 트레이 텍스트·알림처럼 파이썬이 그리는
  부분과, 팝업 HTML/JS가 그리는 부분을 각각 별도의 번역 테이블(`usage_widget/i18n.py`,
  `assets/web/i18n.js`)로 관리합니다. 웹 레이어가 파이썬 모듈을 import할 수 없어서
  같은 키를 두 파일에 손으로 맞춰 유지합니다. 트레이 메뉴 텍스트는 매번 다시 평가되는
  콜백이라 설정에서 언어를 바꾸면 재시작 없이 다음에 우클릭할 때 바로 반영되고, 설정
  화면이 들어 있는 사용량 팝업도 그 자리에서 새 언어로 바뀝니다.
- 실행 직후 뜨는 짧은 알림은 `pystray`의 `icon.run(setup=...)` 콜백으로 구현했습니다
  — 트레이 아이콘이 실제로 등록된 다음에만 호출되는 지점이라, 알림을 붙일 트레이
  항목이 아직 없는 시점에 `notify()`를 부르는 상황을 피할 수 있습니다. 사용량 팝업을
  고정핀 박은 채로 강제로 띄우는 방식은, 애초에 트레이 상주 방식을 택한 이유(창을
  계속 띄워두면 Always-on-top 고정과 다를 게 없어짐)와 부딪혀서 채택하지 않았습니다.
- `config.json`은 어떤 버전이 마지막으로 저장했든 다음 실행(소스든 exe든, 버전이
  올라갔든 내려갔든)이 그대로 읽습니다. 그래서 `Config.load()`는 모르는 필드는
  무시하고, JSON 자체가 깨졌거나 값 타입이 안 맞는 등 아예 파싱이 안 되는 경우도
  크래시 대신 기본값으로 조용히 폴백합니다 — 설정값이 날아가는 정도로 끝나고, 로그인
  세션(별도 파일)에는 영향이 없습니다.
- 중복 실행 방지는 로컬 TCP 포트(`127.0.0.1`의 고정 포트) 바인딩을 뮤텍스처럼
  써서 구현했습니다 — Windows 네임드 뮤텍스나 유닉스 PID 파일과 달리 OS 구분
  없이 동일하게 동작하고, 프로세스가 죽어도 OS가 포트를 자동으로 풀어줘서 별도
  정리 로직이 필요 없습니다. 이미 실행 중이면 두 번째 실행은 `init_gui()`도 뜨기
  전에 `tkinter` 네이티브 메시지박스로 안내 후 즉시 종료합니다(이 프로세스는
  어차피 바로 끝날 거라 pywebview를 부팅시킬 필요가 없어서).
- 자동 업데이트가 실패하면(너무 오래된 설치본, 네트워크 문제 등) 실패 알림과
  함께 GitHub Releases 페이지를 자동으로 열어서, 자동 업데이트가 안 되더라도
  수동 다운로드로 바로 이어지게 합니다. 알림에는 실패한 단계(받기·저장·교체
  도우미 실행)와 원인 분류(인증서·차단·네트워크·권한)가 들어가고, 같은 내용이
  `update.log`에 남습니다.

</details>

<details>
<summary><b>📁 프로젝트 구조</b></summary>
<br>

```
usage_widget/
├─ main.py              # 진입점 — 트레이 아이콘, 백그라운드 스레드, 메뉴 콜백
├─ webui.py              # pywebview 창 생성/위치/유리 창/js_api 브릿지 (사용량 팝업 · 스플래시 · 미니 모드)
├─ fetcher.py            # claude.ai 비공식 API 호출 (Playwright headless)
├─ auth.py               # 최초 로그인 (실제 Chrome) + 세션 쿠키 저장
├─ config.py             # 설정값 로드/저장 (config.json)
├─ usage_history.py      # 사용량 기록 저장 (SQLite) · 소진 예측 · 하루별 사용량
├─ i18n.py               # 트레이/알림 텍스트 번역 테이블 (ko/en/ja/zh-CN)
├─ tray_icon.py          # 트레이 아이콘 이미지 렌더링 (Pillow, 5가지 스타일 · 미니 모드가 켜졌을 때의 로고)
├─ self_update.py        # 자동 업데이트 다운로드/스테이징/재시작 헬퍼, 실패 원인 분류·update.log
├─ update_check.py       # GitHub Releases API로 최신 버전 확인, HTTPS 검증 설정(truststore)
├─ single_instance.py    # 중복 실행 방지 (로컬 포트 바인딩)
├─ autostart.py          # Windows 시작프로그램 등록 (레지스트리)
├─ paths.py              # OS별 로컬 데이터 폴더 경로
└─ assets/
   ├─ web/               # 팝업 화면 (HTML/CSS/JS)
   │  ├─ usage.html        # 사용량 팝업 (사용량 · 설정 · 로그인 안내 화면, 계정 메뉴)
   │  ├─ splash.html       # 시작 로딩 화면
   │  ├─ strip.html        # (Windows) 작업표시줄 위 미니 모드 창
   │  ├─ common.css / common.js    # 공통 스타일 · 리사이즈 그립 · 테마 · 유리 진하기
   │  └─ i18n.js                    # 팝업용 번역 테이블 (i18n.py와 별개, 손으로 동기화)
   └─ fonts/             # Pretendard (번들 폰트)

installer/
└─ ClaudeUsageWidget.wxs  # WiX MSI 설치 스크립트

.github/workflows/
└─ release.yml            # v* 태그 push 시 Windows/macOS 빌드 + GitHub Release

run.py                     # PyInstaller 진입점 (usage_widget.main.run 호출)
```

</details>

<details>
<summary><b>소스에서 직접 실행하기</b></summary>
<br>

**요구 사항**: Python 3.10+, Google Chrome (로그인 시 실제 Chrome 채널을 사용합니다)

```bash
python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate  # macOS/Linux
pip install -e .
playwright install chromium
python -m usage_widget.main
```

다른 PC에서 이어서 개발할 때 필요한 세팅(로그인 세션 저장 위치, 웹 UI 미리보기 팁 등)은
[DEVELOPMENT.md](DEVELOPMENT.md)를 참고하세요.

</details>

<details>
<summary><b>배포용 실행 파일 직접 빌드하기 (Windows)</b></summary>
<br>

```bash
pip install -e ".[build]"
pyinstaller --onefile --windowed --name AIUsageWidget --icon installer/icon/ClaudeUsageWidget.ico --add-data "usage_widget/assets;usage_widget/assets" run.py
```

`--icon`을 빼면 실행 파일에 PyInstaller 기본 아이콘이 그대로 붙습니다. `dist/AIUsageWidget.exe`가 생성됩니다. Playwright 드라이버가 통째로
포함되어 exe 용량이 큰 편입니다(수십 MB). macOS는 각자의 macOS 환경에서
같은 명령으로 따로 빌드해야 합니다 (크로스 빌드 불가). `v*` 형태의 git 태그를
push하면 GitHub Actions가 Windows/macOS 빌드를 자동으로 만들어 릴리즈에 올립니다.

</details>

<br>

## 참고

- 개인/팀 내부용으로 만든 도구이며, Anthropic·OpenAI의 공식 제품이 아닙니다.
- 자기 자신의 claude.ai 계정으로만 사용하도록 설계되어 있습니다.
- UI 폰트로 [Pretendard](https://github.com/orioncactus/pretendard)(SIL OFL 1.1 라이선스, `usage_widget/assets/fonts/LICENSE` 참고)를 번들로 포함합니다.
  웹뷰 안에서 CSS `@font-face`로 직접 로드하는 방식이라 별도 OS 등록 없이 Windows/macOS/Linux 어디서나 동일하게 표시됩니다.
- Windows 빌드에는 OpenAI [Codex App Server](https://github.com/openai/codex) rust-v0.178.0(Apache-2.0 라이선스)이 함께 들어 있습니다.
  라이선스 문서는 다운로드 zip의 `third-party-licenses/codex/LICENSE`, `third-party-licenses/codex/NOTICE`에 있습니다.

<br>

<div align="center">
<sub>Built for N2SOFT-AX</sub>
</div>
