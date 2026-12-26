# O_X Macro · Local Mouse Macro Studio

A Windows desktop automation tool: record mouse/keyboard actions and replay them at the original pace, or run a standalone auto-clicker. Includes a script library, global hotkeys, AI-assisted macro generation, and multiple themes.

> **100% local**: all data is stored on your machine in JSON. No telemetry, no uploads.
> Only public system input APIs are used — **no driver-level simulation, process injection, anti-cheat bypass, or window hiding**.

[中文文档](README.zh-CN.md) · [Releases](https://github.com/hxhdsg666/O_X-Macro/releases)

---

## Interface

Top-gallery navigation · graphite Precision Console system · DengXian display / Microsoft YaHei UI body · 9 palettes · single state-driven control buttons

![Clicker · Daylight](docs/screenshots/clicker-light.png)
![Settings · Muyun](docs/screenshots/settings-dark.png)

## Features

- **Auto-clicker** — left/right/middle button, adjustable intervals, follow-cursor or fixed coordinate presets, pause/resume while running
- **Macro recording** — mouse movement (optional), clicks, scroll wheel, optional keyboard; window-bound or global input
- **Playback** — 0.5x–5x speed, loop count, trajectory re-anchoring (back to the recording origin), background event delivery
- **Script library** — search, sort, rename, per-script hotkeys, duplicate, import/export, and a three-state button (Play / Pause / Resume)
- **AI macro generation** — connect any Anthropic/Gemini-compatible API endpoint and describe the action in plain language (API keys stay on your machine)
- **Global hotkeys** — F8 record, F9 play, Esc emergency stop; all customizable. One unified trigger controls both macros and the clicker.
- **UI** — top-gallery navigation (Clicker / Macro Recorder / Script Library / AI Macro / Settings), graphite Precision Console surfaces with 9 palettes, DengXian display + Microsoft YaHei UI body + Bahnschrift numerals, one state-driven start/stop button per engine, responsive breakpoints at 1120/900/780px, English/Chinese switch, wallpaper layer, system tray (the ✕ button minimizes to tray; a custom bottom-right hint window offers a red ✕ to quit completely); see the [visual system](docs/design-system.md)

---

## Installation

### Option 1: Installer (recommended)

Download the installer for your system from [Releases](https://github.com/hxhdsg666/O_X-Macro/releases):

| File | Platform |
|---|---|
| `O_X_Macro_Setup_x64.exe` | Windows 10/11 · 64-bit |
| `O_X_Macro_Setup_arm64.exe` | Windows 11 · ARM64 (when available) |

The installer is a custom dark one-click setup window (switch between Chinese / English at the top
right; defaults to your system language) and installs per-user without an admin prompt:

- **Install folder** — defaults to `%LOCALAPPDATA%\Programs\O_X Macro`; open **Custom settings → Change** to pick another folder, with live required / available disk space
- **Shortcuts** — optional desktop, Start Menu and taskbar shortcuts; hovering the desktop shortcut shows a short description of the app
- **Start with Windows** — enabled by default and stored in the per-user Run key; toggle it later in the app under **Settings → Run → Start with Windows**
- Accept the agreement and click **Install Now**; launch the app on the completion page. Uninstall via **Settings → Apps** or the Start Menu entry; uninstalling also removes the startup entry and shortcuts

User data lives outside the install directory — uninstalling never deletes your macros or settings.

#### Antivirus false positives

Some antivirus engines (including Windows Defender) may flag the installer or `O_X Macro.exe`.
This is a **false positive common to all PyInstaller-packaged Python apps**: the executable is a
self-extracting bundle that unpacks `.dll`/`.pyd` files at runtime, which resembles packer behavior.
The source code is fully open in this repository — you can audit it or run from source (Option 2).

If your AV blocks it: choose **Allow on device** in Windows Security → Protection history, or add the
install folder (`%LOCALAPPDATA%\Programs\O_X Macro`) to the exclusion list. The app makes no network
connections, writes only to that folder and `%APPDATA%\O_X_Macro`, and contains no installer payload
beyond its own Python runtime.

### Option 2: Run from source

Requires Windows 10/11 and Python 3.11+. A normal user account is enough — no administrator privileges needed.

```bash
git clone https://github.com/hxhdsg666/O_X-Macro.git
cd O_X-Macro
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

High-DPI scaling is handled at startup (`PassThrough`), so 125% / 150% display scaling won't cause coordinate drift.

---

## Data storage

Everything is written locally, per user:

| Data | Location |
|---|---|
| Macros | `%APPDATA%\O_X_Macro\macros\` |
| Settings / theme / language | `%APPDATA%\O_X_Macro\config.json` |
| Coordinate presets | `%APPDATA%\O_X_Macro\coords.json` |
| Backups | `%APPDATA%\O_X_Macro\backups\` |

No data is collected or uploaded. The AI feature only contacts the provider you explicitly configure with your own endpoint and key.

---

## Project structure

```
O_X-Macro/
├── main.py                  Entry point: QApplication, styles, splash screen
├── requirements.txt         Runtime dependencies
├── app/
│   ├── __init__.py          Version metadata
│   ├── boot.py              Startup flow
│   ├── config.py            Settings I/O (batched writes)
│   ├── i18n.py              EN/ZH dictionaries and translation
│   ├── theme.py             Themes
│   ├── main_window.py       Main window, tray, page routing
│   ├── widgets.py           Shared widgets
│   ├── pages/               Clicker / AI / Recorder / Scripts / Settings / Wallpaper
│   ├── core/                Recorder, playback, hotkeys, input, backup, AI engines
│   ├── assets/              Fonts, icons, brand image
│   └── skills/              Prompt templates for AI macro generation
└── packaging/               Build script and installer definition
```

---

## Building

Build the Windows installer locally (requires [Inno Setup 6](https://jrsoftware.org/isdl.php) and PyInstaller):

```bash
pip install pyinstaller
python packaging/build.py
```

Output goes to `packaging/output/`. Other platforms (ARM64 / macOS / Linux) are built automatically by `.github/workflows/release.yml` when a version tag is pushed, and uploaded to the Release.

---

## Known limitations

- Input simulation uses public system APIs and **does not work against windows running as administrator**. Run this app at the same privilege level as the target.
- Don't manually use the mouse or keyboard during playback — it will conflict with replayed events.
- Mouse-movement recording is off by default; enabling it produces many events, so increase the sampling interval for long recordings.
- macOS / Linux use different global-hotkey and input-permission models; support there is experimental.

---

## License

MIT License — free to use, modify, and distribute commercially. Please keep the attribution and license notice.
