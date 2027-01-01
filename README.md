# huXuh's Macro · Local Mouse Macro Studio

A Windows desktop automation tool: record mouse/keyboard actions and replay them at the original pace, or run a standalone auto-clicker. Includes a script library, global hotkeys, AI-assisted macro generation, and multiple themes.

> **100% local**: all data is stored on your machine in JSON. No telemetry, no uploads.
> Only public system input APIs are used — **no driver-level simulation, process injection, anti-cheat bypass, or window hiding**.

[中文文档](README.zh-CN.md) · [Releases](https://github.com/hxhdsg666/huXuh-Macro/releases)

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

## Mobile edition (Android overlay shell + mobile PWA)

The mobile edition lives in `mobile/`: the same UI and logic runs as a PWA in phone / tablet browsers, or inside the Android native shell (`mobile/android/`) for system-level capabilities.

- **Phone**: bottom 5-tab bar, single-column cards and a floating run bar. **Tablet / iPad**: automatically switches to a sidebar + two-column layout (expanded text rail in landscape); the detected device and layout are shown live in Settings → Device and the AI environment panel.
- **Android shell (recommended)**: `mobile/android/output/huXuh_Macro_Mobile_1.3.2.apk` (~1.2 MB). After enabling the accessibility service, a **circular photo floating ball** appears: tap it to start / stop tapping, replay the current script, record gestures, pick a point, run **AI screen recognition**, launch **floating AI macro generation**, unified trigger or emergency stop. Tapping and playback use accessibility `dispatchGesture` to work in **any app** (overlays use `TYPE_ACCESSIBILITY_OVERLAY`, so no extra overlay permission is needed).
- **In-page floating ball**: the PWA shows a draggable photo floating ball with the same compact control panel (216px two-column grid; drag the title bar to move, drag the corner handle to resize 176–360px, position and width persisted; **AI Macro runs inline inside the panel** — type, generate and replay without leaving it; within the app page); it hides automatically in the Android shell so the system-level ball takes over.
- **Browser / PWA / iPhone · iPad**: run `python mobile/serve.py` and open the printed LAN address on your phone; add to home screen for full-screen use. In the browser edition tapping and playback work only inside the app page (iOS does not allow cross-app automation).
- Feature parity with desktop: auto tap (rhythm / jitter / repeat / delay / point presets / full-screen map stage / **multi-point sequential & simultaneous tapping** / full-screen picker with drag-crosshair, explicit Confirm and numbered markers), macro recording (tap / long press / swipe, speed / loops / gap, playback stage), script library (search / sort / edit / duplicate / delete / batch / import-export / pick mode), AI macro (16 providers over 4 protocols, **auto-saved endpoint / model / key**, multimodal screen recognition with normalized element bounds, dedicated precision skill `mobile/skills/macro.md`, memory, history, retry / cancel) and settings (9 themes, Chinese / English, show-point-markers toggle, data export/import, device detection); the app opens with an entry splash animation.
- Details, native architecture and limits: [`mobile/README.md`](mobile/README.md) and [`mobile/android/README.md`](mobile/android/README.md).

![Mobile overview](docs/visual-mobile-overview.png)

![Android floating window states](docs/screenshots/mobile-floating-overview.png)

---

## Installation

### Option 1: Installer (recommended)

Download the installer for your system from [Releases](https://github.com/hxhdsg666/huXuh-Macro/releases):

| File | Platform |
|---|---|
| `huXuh_Macro_Setup_x64.exe` | Windows 10/11 · 64-bit |
| `huXuh_Macro_Setup_arm64.exe` | Windows 11 · ARM64 (when available) |
| `huXuh_Macro_Mobile_1.3.2.apk` | Android 8.0+ · phone / tablet (native overlay + accessibility shell) |

The installer is a custom dark one-click setup window (switch between Chinese / English at the top
right; defaults to your system language) and installs per-user without an admin prompt:

- **Android upgrade note** — since v1.3.0 the app is renamed **huXuh's Macro** and uses package `com.huxuh.macro`. Android treats it as a brand-new app: export your backup from the old app first, install the new APK, enable the **huXuh's Macro** accessibility service once, then import the backup and uninstall the old app. Future v1.3.x updates overwrite in place without losing accessibility grants.
- **Install folder** — defaults to `%LOCALAPPDATA%\Programs\huXuh's Macro`; open **Custom settings → Change** to pick another folder, with live required / available disk space
- **Shortcuts** — optional desktop, Start Menu and taskbar shortcuts; hovering the desktop shortcut shows a short description of the app
- **Start with Windows** — enabled by default and stored in the per-user Run key; toggle it later in the app under **Settings → Run → Start with Windows**
- Accept the agreement and click **Install Now**; launch the app on the completion page. Uninstall via **Settings → Apps** or the Start Menu entry; uninstalling also removes the startup entry and shortcuts

User data lives outside the install directory — uninstalling never deletes your macros or settings.

#### Antivirus false positives

Some antivirus engines (including Windows Defender) may flag the installer or `huXuh's Macro.exe`.
This is a **false positive common to all PyInstaller-packaged Python apps**: the executable is a
self-extracting bundle that unpacks `.dll`/`.pyd` files at runtime, which resembles packer behavior.
The source code is fully open in this repository — you can audit it or run from source (Option 2).

If your AV blocks it: choose **Allow on device** in Windows Security → Protection history, or add the
install folder (`%LOCALAPPDATA%\Programs\huXuh's Macro`) to the exclusion list. The app makes no network
connections, writes only to that folder and `%APPDATA%\huXuh_Macro`, and contains no installer payload
beyond its own Python runtime.

### Option 2: Run from source

Requires Windows 10/11 and Python 3.11+. A normal user account is enough — no administrator privileges needed.

```bash
git clone https://github.com/hxhdsg666/huXuh-Macro.git
cd huXuh-Macro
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
| Macros | `%APPDATA%\huXuh_Macro\macros\` |
| Settings / theme / language | `%APPDATA%\huXuh_Macro\config.json` |
| Coordinate presets | `%APPDATA%\huXuh_Macro\coords.json` |
| Backups | `%APPDATA%\huXuh_Macro\backups\` |

No data is collected or uploaded. The AI feature only contacts the provider you explicitly configure with your own endpoint and key.

---

## Project structure

```
huXuh-Macro/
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

### Mobile v4 UX overhaul

- **Persistent accessibility permission**: APKs now use one persistent signing key (`mobile/android/keystore/`) with incrementing `versionCode`, so installing updates over previous fixed-key builds never wipes accessibility grants. Permission status reads `Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES` and startup actions auto-wait for service binding instead of jumping to Settings. (One final uninstall is needed only when upgrading from an older randomly-signed build.)
- **Clean entry animation**: Android 12+ white icon splash preview is replaced by a transparent-icon `#141618` splash that blends straight into the dark branded HTML entry animation; status-bar icon contrast and WebView scrollbar glitches fixed.
- **No-flicker, touch-through floating window**: panels update text/visibility in place (never recreated on ticks) and temporarily allow touch-through during `dispatchGesture` strokes. Four modes — Mini icon capsule (triangle / square / estop / expand), Compact accordion, Full, and Custom module toggles — with point adding, sequential/simultaneous mode, script switching, replay, Continue-last, origin-page replay and AI Macro right in the small window.
- **Visual points & desktop-style breakpoint resume**: persistent touch-through numbered circles with order lines pulse as points fire; full-screen picker drops circles on tap, supports circle drag/reorder/test-tap and explicit Confirm. Playback returns to the recorded app (`moveTaskToFront`) or browser tab/scroll position; pause, stop and emergency stop save a checkpoint resumed by **Continue last** or **hold-to-play**.

### Desktop clicker: multi-point coordinates (sequence / simultaneous)

- The desktop clicker **Click Position** now includes **Multi-point**: pick several positions on screen with numbered circles and order lines (drag to fine-tune, click a circle to reorder/delete, arrow-key pixel nudging, explicit Confirm to save).
- Switch between **Sequential** (clicks 1→2→… with ↑↓ reorder and optional resume-from-last) and **Simultaneous** (fires every point in a rapid micro-timed sequence each beat so each one lands accurately).
- **Dedicated Cycle Count**: in Multi-point mode an independent `Cycle Count` (`multi_cycles`) sets full passes — `0` = infinite, `1` = one complete pass over every point (Sequential 1 cycle taps each point once), never stopping after just the first point.
- **Truly click-through markers**: persistent numbered circles use native Win32 `WS_EX_TRANSPARENT` pass-through, so spots covered by a circle remain clickable by you and receive automated clicks; circles pulse on hits. Existing single-point presets and follow-cursor modes are unchanged.

### v1.3.x: parallel branch switches, UI motion & point schemes

- **Parallel branch switches (desktop + mobile)**: the master power switch is the main breaker — turning it off stops every running task instantly (hotkeys, native overlay tasks included). Each feature has its own branch switch (Clicker / Macro / Scripts / Unified trigger): with the master ON, a disabled branch cannot be started or fired by hotkeys (silently ignored), its buttons gray out, and turning a branch off stops only that branch's running task. Just enable the branch you need to avoid accidental keypresses. Mobile syncs the flags into the native overlay service (`powerOn` + `branches`), so the Java layer enforces the same gates even when the WebView is backgrounded; recording stopped by a branch/master switch keeps the captured events as a silent draft instead of popping a save dialog.
- **Point schemes (desktop multi-point)**: the Multi-point card now has a **Point Schemes** section — save the whole current setup (points + Sequential/Simultaneous + Cycle Count + resume toggle) as a named scheme, keep as many as you like, apply one with a single click (points, order, cycles and resume are all restored), **Update Scheme** writes your tweaks back to the applied scheme, and each row can be deleted. Schemes persist in `schemes.json` and survive restarts; manual edits keep the applied highlight so "Update Scheme" always targets it, while clearing points or re-picking on screen un-applies.
- **UI motion everywhere (with an off switch)**: dialogs pop in with a spring and fade out on close, bottom sheets gain a visible grip plus drag-down-to-dismiss with rubber-band snap-back, toasts slide/fade, buttons/switches/chips have press feedback, panels stagger in per page, and the native overlay panel / mini bar / floating ball animate in and out smoothly on Android. Settings has a **UI animations** toggle (desktop: per-config; mobile: `no-anim` class + `prefers-reduced-motion` fallback) that flattens all of it for low-end devices or motion sensitivity.
- **v1.3.2 motion pass**: every interaction now reacts — global press feedback on all desktop buttons (press-dim + 120ms spring back), segmented controls slide an animated indicator between options, list rows (points / schemes / scripts / events) fade in staggered and fade out on delete, applying a scheme pulses its row border, the recording state LED breathes while recording, status text flashes accent on change, the main window fades in on first show; on mobile a material-style ripple spreads from the touch point on every button/list row, list items cascade in, run/record LEDs breathe, the floating ball glows and boings on tap, toast dots pop in, and branch strips cross-fade their state with a tag pop.
