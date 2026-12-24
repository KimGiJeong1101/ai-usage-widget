<div align="center">

# AI Usage Widget

**Your Claude and Codex usage limits (session / weekly), one glance at the taskbar or menu bar away — no window to open**

[![Latest Release](https://img.shields.io/github/v/release/KimGiJeong1101/ai-usage-widget?label=release&color=4a9eff&style=flat-square)](https://github.com/KimGiJeong1101/ai-usage-widget/releases/latest)
[![Build](https://img.shields.io/github/actions/workflow/status/KimGiJeong1101/ai-usage-widget/release.yml?label=build&style=flat-square)](https://github.com/KimGiJeong1101/ai-usage-widget/actions/workflows/release.yml)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS-6e6e6e?style=flat-square)](#-download)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)](pyproject.toml)

<br>

<img src="docs/screenshot.png" width="420" alt="AI Usage Widget usage popup">

</div>

<br>

<p align="center">
  <a href="#-features">Features</a> •
  <a href="#-preview">Preview</a> •
  <a href="#-download">Download</a> •
  <a href="#usage">Usage</a> •
  <a href="#-tech-stack">Tech Stack</a> •
  <a href="#-architecture">Architecture</a> •
  <a href="#-for-developers">For Developers</a> •
  <a href="#notes">Notes</a>
</p>

<p align="center">
  <sub><a href="README.md">한국어</a> · English</sub>
</p>

<br>

> [!WARNING]
> **This is an unofficial tool.** It is a personal project with no affiliation to Anthropic or OpenAI, and it is not permitted or endorsed by either company.
>
> The widget runs your signed-in Chrome without a window and, on the interval you set, automatically reads your usage from undocumented endpoints the claude.ai web app uses internally.
> Anthropic's [Consumer Terms](https://www.anthropic.com/legal/consumer-terms) prohibit accessing the Services through automated means such as bots or scripts,
> except through an API key or where Anthropic explicitly permits it, so this approach may fall under that clause.
>
> - Responsibility for a terms violation lies with the account owner, so your account could be restricted while you use this. Please use it with that understanding.
> - Your login cookies are stored only on your PC and are never sent anywhere other than claude.ai.
> - It may stop working without notice if Anthropic changes its endpoints or policies.
>
> Codex usage is read through OpenAI's published Codex App Server, which ships inside the Windows build. Codex sign-in uses the ChatGPT login in your default browser.
> The credentials are stored in the widget's data folder on your PC.

## ✨ Features

<table>
<tr>
<td width="33%" valign="top">

### 📊 Always-visible usage
On Windows, a small mini mode window sits right above the taskbar, showing a large percentage, a bar, and the time left until reset for both the session and weekly limits. Drag it anywhere; turn it off and on with its × or the mini mode button in the popup. While mini mode is off, the tray icon shows usage instead. On macOS, the menu bar icon shows session (5-hour) usage. Session and weekly % also appear in the tray tooltip. One click opens a detail popup listing every limit — session, weekly, and per-model ones (e.g. Fable) — and you get a notification when any limit hits 80% or 90%.

</td>
<td width="33%" valign="top">

### 📈 Forecast · this week's usage
For the session and weekly limits, shows roughly when you'll hit the limit at your current pace (or where you'll be at reset if you won't), how many more full 5-hour sessions your weekly limit allows, and bars for each day this week. It's computed from history recorded while the app runs; when there isn't enough yet, it says it's still collecting instead of showing made-up numbers.

</td>
<td width="33%" valign="top">

### 🔔 Limit reset alert
When a limit you had used 80% or more of resets, you get a "you can use it again" notification. You can turn it off in Settings.

</td>
</tr>
<tr>
<td width="33%" valign="top">

### 🗂️ All in one window
Settings open from the gear at the bottom of the popup, and your account from the email under the title — all inside the same window.

</td>
<td width="33%" valign="top">

### 📌 Pin a popup open
By default the popup closes when you click elsewhere or move the mouse away; the pin button keeps it open, and a close button appears while pinned.

</td>
<td width="33%" valign="top">

### 💧 Frosted glass window
On Windows 10 and later the popup is a glass window that softly blurs what's behind it. Set its strength with Opacity in Settings — text always stays crisp.

</td>
</tr>
<tr>
<td width="33%" valign="top">

### 🎨 5 tray icon styles
Donut gauge / battery / bar / number / dual bars (session + weekly at once) — pick your favorite, switch anytime in Settings. On Windows the tray shows just the app logo while mini mode is on.

</td>
<td width="33%" valign="top">

### 🔑 Account management
Click the email under the popup title to see your account, switch services (Windows), switch accounts, or log out (logging out fully pauses tracking).

</td>
<td width="33%" valign="top">

### 🚀 Launch at startup
Toggle whether the app launches automatically when you turn your PC on (Windows).

</td>
</tr>
<tr>
<td width="33%" valign="top">

### 🔐 Log in once
Your session stays signed in after that — no need to log in again even after a reboot.

</td>
<td width="33%" valign="top">

### ⬆️ Update check
The right-click menu always shows the current version; click it to check on the spot. If a new version exists, Windows applies it right there. If it fails, you're told which step failed and why, and a log line is kept.

</td>
<td width="33%" valign="top">

### 💻🍎 Cross-platform
One codebase, builds for both Windows and macOS.

</td>
</tr>
<tr>
<td width="33%" valign="top">

### 🌐 Multi-language
Supports 한국어 / English / 日本語 / 中文(简体). Switch instantly in Settings — the tray menu picks it up right away.

</td>
<td width="33%" valign="top">

### 🔒 Single-instance guard
Detects if it's already running and quits quietly after letting you know, instead of ending up with several tray icons.

</td>
<td width="33%" valign="top">

### 🔄 Instant refresh · resizing
"Refresh" at the bottom of the popup fetches the latest data immediately, and background auto-refresh results show up in an open popup right away. Drag the bottom-right handle to resize.

</td>
</tr>
</table>

<br>

## 🖼️ Preview

<div align="center">

<table>
<tr>
<td align="center" width="50%">
<img src="docs/screenshot.png" width="300" alt="Usage popup"><br>
<sub>Usage popup — opens near the tray icon, and closes automatically when you click elsewhere or move the mouse away unless pinned with 📌</sub>
</td>
<td align="center" width="50%">
<img src="docs/screenshot-dark.png" width="300" alt="Usage popup in dark theme"><br>
<sub>Dark theme — on Windows 10 and later the window is frosted glass that blurs what's behind it</sub>
</td>
</tr>
</table>

<br>

<table>
<tr>
<td align="center" width="50%">
<img src="docs/screenshot-settings.png" width="260" alt="Settings screen"><br>
<sub>Settings — opened from the gear in the same window. Language / theme / tray icon / (Windows) opacity / auto-refresh interval / (Windows) launch at startup / limit reset alert. Current version and a GitHub link at the bottom</sub>
</td>
<td align="center" width="50%">
<img src="docs/screenshot-account.png" width="260" alt="Account menu"><br>
<sub>Account — click the email under the title for account info and switch service / switch account / log out</sub>
</td>
</tr>
</table>

<br>

<img src="docs/screenshot-strip.png" width="300" alt="Mini mode window"><br>
<sub>(Windows) Mini mode — sits right above the taskbar, showing session and weekly usage and the time left until each resets</sub>

<br><br>

<img src="docs/screenshot-splash.png" width="220" alt="Startup loading screen"><br>
<sub>A brief loading screen right after launch — a tray notification confirms it once more as it fades out</sub>

<sub>(Screenshots show the Korean UI, the app's default language)</sub>

</div>

<br>

## 📥 Download

No Python install needed — these are ready-to-run builds. The links below always point to the **latest release**.

<div align="center">

| OS | Format | Download |
| :---: | :---: | :---: |
| 💻 Windows | Installer (.msi, adds Start Menu / desktop shortcuts) | **[Download](https://github.com/KimGiJeong1101/ai-usage-widget/releases/latest/download/AIUsageWidget.msi)** |
| 💻 Windows | Portable (.zip) | **[Download](https://github.com/KimGiJeong1101/ai-usage-widget/releases/latest/download/AIUsageWidget-win.zip)** |
| 🍎 macOS (Apple Silicon) | Disk image (.dmg) | **[Download](https://github.com/KimGiJeong1101/ai-usage-widget/releases/latest/download/AIUsageWidget-mac.dmg)** |
| 🍎 macOS (Apple Silicon) | App bundle (.zip) | **[Download](https://github.com/KimGiJeong1101/ai-usage-widget/releases/latest/download/AIUsageWidget-mac.zip)** |

</div>

> [!WARNING]
> **The macOS build hasn't been verified on a real Mac yet, and it's currently Apple Silicon (M1+) only.** GitHub Actions' `macos-latest` runner is arm64, so that's what the build comes out as — it won't run at all on an Intel Mac (wrong architecture). If you run into trouble on macOS, please open an issue.

> [!IMPORTANT]
> **Claude login requires Google Chrome.** Choose **Log in with Claude** to open the installed browser.

<details>
<summary><b>Seeing a warning when you run it?</b></summary>
<br>

These builds aren't code-signed, so the warnings below are expected — not a sign anything's wrong.

- **Windows**: If SmartScreen says "unknown publisher" → **More info** → **Run anyway**
- **macOS**: If you see "unidentified developer" → right-click the file → **Open**

</details>

<br>

## Usage

If you have no saved login, a service picker opens. Choose **Log in with Claude** or **Log in with Codex**.
Codex opens the ChatGPT login in your default browser. Codex is Windows-only for now; on macOS it is still coming soon.
If you close the picker, click the tray icon to reopen it.
Once you sign in, the widget uses your saved session to load usage.

<img src="docs/screenshot-services.png" width="300" alt="Service picker with Claude and Codex login buttons">

| Action | Result |
| --- | --- |
| (Windows) Click the mini mode window | Opens the usage popup, same as a left-click. Drag the window to move it out of the way for now; when you turn mini mode off and on again, it comes back to its spot right above the tray. Hover to reveal × and turn mini mode off |
| Left-click | Opens the usage popup: session/weekly usage %, reset times, forecast, and daily usage this week (appears near the tray icon, closes automatically when you click elsewhere or move the mouse away) |
| (Windows) Mini mode button on the popup | Turns mini mode on or off; blue while it's on |
| 📌 on the popup | Pin the popup open; a close button appears while pinned |
| "Refresh" at the bottom of the popup | Refresh immediately; if it fails, it turns into a "Retry" button |
| Gear at the bottom of the popup | Open the settings screen in the same window; it doesn't close when you click elsewhere |
| Email under the popup title | Account info (name, email, organization) and (Windows) switch to the other service / switch account / log out. Switch account signs in to the current service again on Windows; on macOS it opens the service picker (your current session stays until you choose a service) |
| Bottom-right handle on the popup | Drag to resize |
| Right-click → Open | Same as left-click — opens the usage popup. When logged out, it shows a log-in screen |
| Right-click → Settings | Opens the usage popup on the settings screen: language, theme, tray icon style (on Windows, shown while mini mode is off), (Windows) opacity, auto-refresh interval (pick from 10 sec to 60 min, or enter seconds), (Windows) launch at startup, limit reset alert |
| (Windows) Right-click → Mini mode | Turns the mini mode window above the taskbar on or off |
| Right-click → Current version: vX.Y.Z | Click to check for updates right there — a notification if you're current, an in-place update on Windows if not, or the download page otherwise |
| Right-click → Quit | Fully exits the widget |

### When updates fail

On PCs with security software, such as work machines, the update check or the automatic update can be blocked.
Updates trust the Windows certificate store (the Keychain on macOS) the same way your browser does, so if GitHub opens in your browser,
updating usually works even when security software inspects HTTPS.
If an update still fails, the notification says which step failed and the likely cause (HTTPS inspection, a firewall or proxy, antivirus),
and a failed automatic update opens the download page so you can grab the zip and replace the exe yourself.

Using the OS certificate store started in v0.5.3. If updates were blocked by a certificate error on v0.5.2 or earlier,
the automatic update still downloads the old way and stays blocked, so download v0.5.3 or later manually once and replace the exe.

Each failure adds a line to the file below (the last 200 lines are kept). Please attach it when reporting a problem.

- Windows: `%LOCALAPPDATA%\ClaudeUsageWidget\ClaudeUsageWidget\update.log`
- macOS: `~/Library/Application Support/ClaudeUsageWidget/update.log`

Failed usage refreshes are logged to `error.log` in the same folder (since v0.6.4, last 200 lines).
Since v0.6.5 it also records when fetched usage couldn't be shown in the popup or mini mode.
A failure that keeps repeating for the same reason is written once, and a `recovered` line is added when it works again.
If your usage looks stuck, please attach this file too.

<br>

## 🔧 Tech Stack

| Area | Technology |
| --- | --- |
| Language | Python 3.10+ |
| Tray icon | [`pystray`](https://github.com/moses-palmer/pystray) + [Pillow](https://python-pillow.org), rendered on the fly |
| Popup UI | [`pywebview`](https://pywebview.flowrl.com/) — plain HTML/CSS/JS over the OS's built-in webview (WebView2 / WKWebView) |
| Usage fetch & login | [Playwright](https://playwright.dev)'s headless browser context (real Chrome channel) |
| Update check & download | [`httpx`](https://www.python-httpx.org) + [`truststore`](https://github.com/sethmlarson/truststore) (HTTPS verified against the OS certificate store) |
| Packaging | [PyInstaller](https://pyinstaller.org) (onefile) |
| Windows installer | [WiX Toolset](https://wixtoolset.org) v5 |
| CI/CD | GitHub Actions (`windows-latest` + `macos-latest` auto-build → GitHub Releases) |
| Font | [Pretendard](https://github.com/orioncactus/pretendard) (SIL OFL 1.1, bundled) |

<br>

## 🏗️ Architecture

```mermaid
flowchart TB
    subgraph Proc["AIUsageWidget.exe (one Python process)"]
        Splash["Startup loading screen\n(pywebview)"]
        Tray["Tray icon\n(pystray)"]
        Strip["(Windows) mini mode\n(pywebview)"]
        Refresh["Background refresh thread\n(every N seconds)"]
        UpdateLoop["Update-check thread\n(every 6 hours)"]
        Popups["Usage popup\nusage · settings · account screens\n(pywebview)"]
    end

    subgraph LocalData["Local per-user data folder"]
        Config[("config.json\nsettings")]
        Session[("session_state.json\nlogin session cookie")]
        History[("usage_history.sqlite3\nusage history (8 days)")]
    end

    subgraph External["External"]
        Chrome["Real Chrome\n(first login only)"]
        ClaudeAPI["claude.ai unofficial API\n(Cloudflare bypass via\nheadless Playwright)"]
        GitHub["GitHub Releases API"]
    end

    Splash -- "once login check + first fetch finish" --> Tray
    Tray -- "left/right-click" --> Popups
    Popups <--> Config
    Refresh -- "only when session expired" --> Chrome
    Chrome --> Session
    Session --> Refresh
    Refresh -- "headless browser context" --> ClaudeAPI
    Refresh --> Tray
    Refresh --> Strip
    Strip -- "click" --> Popups
    Refresh -- "records each fetch" --> History
    History -- "forecast · daily usage" --> Popups
    UpdateLoop --> GitHub
    UpdateLoop -- "new version found" --> Tray
```

- **claude.ai has no official API**, so a headless Playwright context calls the same
  unofficial endpoint claude.ai's own web app uses internally. A real browser
  window (Chrome) only opens for the very first login; the session cookie it
  saves drives every refresh after that.
- **There's no separate server** — settings/session are plain local files, and
  update checks hit the GitHub Releases API directly.
- The tray icon, background threads, and popup windows are all **threads inside
  the same process** — the pywebview windows talk back to Python through the
  js_api bridge in `webui.py`.

<br>

## 🛠️ For Developers

<details>
<summary><b>How it works (details)</b></summary>
<br>

**Core logic — how the auto-update relaunch is actually sequenced**

The single most complex part of this codebase (shaped by three separate bugs found in real use), as a flowchart.

```mermaid
flowchart TD
    A["Right-click → Update now"] --> B["Download the latest zip,\nstage the new exe alongside"]
    B --> C["Write a relaunch script\n(spawns cmd.exe detached with\nPYINSTALLER_RESET_ENVIRONMENT=1)"]
    C --> D["This process stop()s and\nfully exits"]
    D --> E["cmd.exe waits for\nthis process's PID to exit"]
    E --> F["Move the new exe\ninto place"]
    F --> G["Launch the new exe"]
    G --> H["timeout for 2s\n(gives the new exe's bootloader\ntime to query its parent)"]
    H --> I["The script deletes itself"]
```

A running process replacing itself with a new exe and relaunching immediately
trips PyInstaller 6.9+'s bootloader security check — routing through an
unrelated parent process instead (D→E) is what sidesteps it, not letting the
child inherit the parent's environment (C) is a separate fix, and giving the
parent time before it disappears (H) is a third, independent one — each was a
different crash found in real use. More detail below.

- claude.ai doesn't offer an official public API for this usage data.
- So this project replicates the unofficial endpoint the claude.ai web app itself calls
  internally (`/api/organizations/{org_id}/usage`). **It can stop working any time
  claude.ai changes its UI or internals.**
- Chrome opens when you choose **Log in with Claude**; the session
  cookie it saves is what drives every refresh after that. No account credentials
  are ever stored, and the session cookie lives only in the local per-user data
  folder (the OS's standard path).
- claude.ai sits behind Cloudflare bot protection, which blocks plain HTTP clients
  (`httpx` and the like). This project routes requests through a headless
  Playwright browser context instead (without rendering a full page) to get past
  that.
- "Log out" isn't just clearing the session — it's a real paused state that fully
  stops background refreshing and automatic re-login attempts until you sign back
  in.
- Windows auto-start is registered via the `HKEY_CURRENT_USER` registry Run key,
  with no admin rights required.
- The popup UI is built with [`pywebview`](https://pywebview.flowrl.com/) — each popup window hosts the
  OS's built-in webview (WebView2 on Windows, WKWebView on macOS) and is drawn
  with HTML/CSS/JS on top of it, while the tray/login/settings/auto-start logic
  stays plain Python. Settings and the account menu aren't separate windows —
  they live inside the usage popup as a screen (settings) and a menu (account).
- On Windows 10 and later the window background is made transparent and acrylic
  blur is turned on with `SetWindowCompositionAttribute`, so the popup is frosted
  glass over whatever is behind it. Acrylic leaves a square blur halo when combined
  with `SetWindowRgn` corner clipping, so Windows 10 keeps square corners and
  Windows 11 uses the rounded corners the OS draws. Where glass isn't available
  (macOS, older Windows) the window stays opaque with `SetWindowRgn` rounded corners.
- Frameless windows have no OS resize border, so resizing a popup calls
  `window.resize()` directly from Python by however far you dragged the
  bottom-right handle.
- On the glass window, the Opacity setting controls how strong the background is
  (text stays crisp), because making the whole window translucent with
  `WS_EX_LAYERED` turns acrylic blur off. On Windows without glass, it still fades
  the entire window (text included) via `WS_EX_LAYERED` + `SetLayeredWindowAttributes`.
- The forecast and daily usage come from history stored in a local SQLite file
  (`usage_history.sqlite3`, kept for 8 days) every time usage is fetched. The
  forecast is when a limit would reach 100% if it keeps rising at its current pace
  (the last 60 minutes for the session, the average since the week started for
  weekly); if it won't before the reset, the expected percentage at reset is shown
  instead. Weekly uses the average so that a short morning of history after the PC
  was off overnight doesn't turn into "you'll hit the limit tomorrow". It says it's
  still measuring with less than 10 minutes of session history, or for the first
  12 hours of the week.
  "Sessions left" uses how much the weekly limit rose during past sessions where
  the session went up 10 points or more (an average across models), and appears
  once there are 3 such sessions. The reset alert fires when a limit that was at 80% or more drops by 20
  points or more (treated as a reset).
- Update checks compare the running version against the latest GitHub Releases
  tag, so no separate update server is needed. The tray menu's "current version"
  item is always visible; clicking it checks immediately (just a notification if
  you're current, straight into the update if not) — the same check also runs
  periodically in the background.
- Clicking "Update now" on Windows downloads the latest portable zip, stages it,
  and spawns a **detached cmd.exe helper**. That helper (1) waits for this
  process to fully exit, (2) only then moves the new file into place, and
  (3) launches it. A running process replacing itself with a new exe and
  relaunching immediately trips PyInstaller 6.9+'s bootloader security check
  ("if this exe looks like it was spawned by an identical exe, verify the parent
  process is really still running that exact file") — routing through an
  unrelated parent process (cmd.exe) sidesteps that entirely. Two more things had
  to be lined up: the child process needed `PYINSTALLER_RESET_ENVIRONMENT=1` so
  it wouldn't inherit the parent's bootloader bookkeeping, and the helper needed a
  short delay after launching the new exe before deleting itself, since exiting
  too fast left the new exe's bootloader unable to query a parent that had
  already vanished. macOS can't use the same trick given its `.app` bundle
  structure, so it's still download-page-only there.
- Releases ship both a fixed filename (`AIUsageWidget-win.zip`, for example —
  the auto-updater and README download links use it to always point at the
  latest release) and a versioned copy
  (`AIUsageWidget-0.6.1-win.zip`) for humans to tell builds apart. The latter
  is only visible on the [Releases page](https://github.com/KimGiJeong1101/ai-usage-widget/releases).
  In v0.6.1 the fixed names changed from `ClaudeUsageWidget-` to `AIUsageWidget-`;
  the same ZIP is still uploaded as `ClaudeUsageWidget-win.zip` so v0.6.0 and
  earlier can keep updating themselves.
- There used to be a gap right after launch — before the login check and first
  usage fetch finished, the tray icon didn't exist yet, so nothing showed up on
  screen at all. A small loading screen now covers that gap: the check/fetch
  moved to a background thread, pywebview's event loop starts immediately so the
  loading screen can actually render, and once everything's ready that screen
  closes and the tray icon appears. The loading screen always shows
  **AI Usage Widget**, regardless of the selected service.
- Language (한국어/English/日本語/中文(简体)) is managed as two separate translation
  tables — one for whatever Python itself draws (tray text, notifications,
  `usage_widget/i18n.py`), one for whatever the popup HTML/JS draws
  (`assets/web/i18n.js`) — kept in sync by hand since the web layer can't import
  a Python module. Tray menu labels are callables re-evaluated every time the
  menu is about to be shown, so a language change in Settings takes effect on the
  next right-click with no restart, and the usage popup that holds the settings
  screen switches to the new language on the spot.
- The short notification right after launch is implemented via `pystray`'s
  `icon.run(setup=...)` callback — it only fires once the icon has actually been
  registered in the tray, avoiding a `notify()` call before there's anything to
  attach it to. Forcing the usage popup open, pinned, on every launch was
  considered and rejected — it fights the whole reason this app lives in the
  tray in the first place (a window left open all the time is no different from
  pinning the Claude app itself always-on-top).
- `config.json` is read by whatever version happens to run next — source or exe,
  a newer or older one — since it's shared across all of them. `Config.load()`
  drops any field it doesn't recognize, and falls back to defaults entirely
  (rather than crashing) if the file can't be parsed at all — invalid JSON, a
  write that got cut off mid-save, a value of the wrong type. Worst case, your
  preferences reset; the login session (a separate file) is never affected.
- The single-instance guard binds a fixed local TCP port as a mutex — unlike a
  Windows named mutex or a Unix PID file, it works identically regardless of OS,
  and the OS releases the port automatically if the process dies, so there's
  nothing to clean up. If another instance already holds it, the second launch
  shows a native `tkinter` message box (before `init_gui()` even runs) and exits
  immediately — no need to boot up pywebview for a process that's about to end
  anyway.
- If an automatic update fails (a very old install, a network hiccup, etc.), the
  failure notification is followed by opening the GitHub Releases page
  automatically, so a failed automatic update still ends with manual download
  one click away. The notification names the failed step (download, save, or
  starting the updater) and a cause category (certificate, blocked, network,
  permission), and the same details go into `update.log`.

</details>

<details>
<summary><b>📁 Project structure</b></summary>
<br>

```
usage_widget/
├─ main.py              # Entry point — tray icon, background threads, menu callbacks
├─ webui.py              # pywebview window creation/positioning/glass window/js_api bridge (usage popup · splash · mini mode)
├─ fetcher.py            # Calls the claude.ai unofficial API (headless Playwright)
├─ auth.py               # First-time login (real Chrome) + saves the session cookie
├─ config.py             # Loads/saves settings (config.json)
├─ usage_history.py      # Stores usage history (SQLite) · forecast · daily usage
├─ i18n.py               # Tray/notification translation table (ko/en/ja/zh-CN)
├─ tray_icon.py          # Renders the tray icon image (Pillow, 5 styles · logo while mini mode is on)
├─ self_update.py        # Downloads/stages/relaunches for auto-update, classifies failures, writes update.log
├─ update_check.py       # Checks the latest version via the GitHub Releases API, HTTPS verification (truststore)
├─ single_instance.py    # Single-instance guard (local port binding)
├─ autostart.py          # Registers Windows launch-at-startup (registry)
├─ paths.py              # Per-OS local data folder paths
└─ assets/
   ├─ web/               # Popup screens (HTML/CSS/JS)
   │  ├─ usage.html        # Usage popup (usage · settings · log-in screens, account menu)
   │  ├─ splash.html       # Startup loading screen
   │  ├─ strip.html        # (Windows) mini mode window above the taskbar
   │  ├─ common.css / common.js    # Shared styling · resize grip · theme · glass strength
   │  └─ i18n.js                    # Popup-side translation table (separate from i18n.py, synced by hand)
   └─ fonts/             # Pretendard (bundled font)

installer/
└─ ClaudeUsageWidget.wxs  # WiX MSI installer script

.github/workflows/
└─ release.yml            # Builds Windows/macOS and cuts a GitHub Release on a v* tag push

run.py                     # PyInstaller entry point (calls usage_widget.main.run)
```

</details>

<details>
<summary><b>Running from source</b></summary>
<br>

**Requirements**: Python 3.10+, Google Chrome (login uses the real Chrome channel)

```bash
python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate  # macOS/Linux
pip install -e .
playwright install chromium
python -m usage_widget.main
```

For setup you'll need when continuing development on another PC (where the login
session is stored, tips for previewing the web UI, etc.), see
[DEVELOPMENT.md](DEVELOPMENT.md).

</details>

<details>
<summary><b>Building a distributable executable yourself (Windows)</b></summary>
<br>

```bash
pip install -e ".[build]"
pyinstaller --onefile --windowed --name AIUsageWidget --icon installer/icon/ClaudeUsageWidget.ico --add-data "usage_widget/assets;usage_widget/assets" run.py
```

Drop `--icon` and the executable keeps PyInstaller's default icon. This produces
`dist/AIUsageWidget.exe`. Bundling the whole Playwright driver makes the exe
fairly large (tens of MB). macOS has to be built on an actual macOS machine with
the same command (no cross-building). Pushing a `v*`-style git tag makes GitHub
Actions build both Windows and macOS automatically and attach them to a release.

</details>

<br>

## Notes

- Built for personal/internal team use — not an official Anthropic or OpenAI product.
- Designed to be used only with your own claude.ai account.
- Bundles [Pretendard](https://github.com/orioncactus/pretendard) (SIL OFL 1.1 license, see
  `usage_widget/assets/fonts/LICENSE`) as its UI font — loaded directly inside the
  webview via CSS `@font-face`, so it renders identically on Windows/macOS/Linux
  with no separate OS-level installation.
- The Windows build bundles OpenAI's [Codex App Server](https://github.com/openai/codex) rust-v0.178.0 (Apache-2.0).
  Its license files are in the download zip as `third-party-licenses/codex/LICENSE` and `third-party-licenses/codex/NOTICE`.

<br>

<div align="center">
<sub>Built for N2SOFT-AX</sub>
</div>
