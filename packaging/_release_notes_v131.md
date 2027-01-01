# huXuh's Macro v1.3.2

## 中文

### 并联支路开关(桌面 + 手机)
- **总开关 = 总闸**:关闭立即停止一切正在运行的任务(连点 / 回放 / 录制 / 原生悬浮窗任务)。
- **支路开关**:连点、宏、脚本库、统一触发各有独立支路(设置页集中一排,各功能页顶部有支路状态条)。总闸开着时,关闭的支路无法启动、硬件热键静默不触发、按钮置灰;只开对应支路即可单独使用,不怕其他键位误触。
- 开关标志同步进原生悬浮窗服务,WebView 退到后台时 Java 层同样拦截;被关停的录制会静默保留为草稿,不弹保存窗。

### 多点位循环轮数
- 连点器新增「循环次数(轮)」:`0` = 无限、`1` = 所有点完整走一遍(先后顺序每点各一次 / 同时点一拍全点);JS 引擎与原生 `dispatchGesture` 引擎同步生效。

### 点位方案(桌面,新功能)
- 多点位整套配置(点位 + 先后顺序/同时点 + 轮数)可「存为方案」命名保存,支持多套并存、一键套用(高亮脉冲)、更新写回、删除,重启后保留。

### 界面动效大扩
- **桌面**:全局按钮按压缩放回弹、分段控件滑块动画、列表行错落入场/删除淡出、方案套用边框脉冲、录制呼吸灯、状态文本闪现、主窗淡入登场。
- **手机**:全局触点涟漪、列表瀑布入场、状态灯呼吸、悬浮球光圈呼吸与点击弹跳、支路标签弹跳、Toast 圆点弹入、弹窗遮罩轻毛玻璃。
- 所有动效受「界面动效」开关控制,并自动响应系统 `prefers-reduced-motion`。

### 英文界面修复
- 修复英文模式下热键提示胶囊(如把回放热键绑到鼠标右键时显示「鼠标右键」)与独立工作区窗口标题栏(「置顶」)的中文残留;补齐 9 条缺失英文词条;新增审计脚本确认英文界面 0 中文残留。

### 其他
- 修复手机底部弹层下拉手势监听绑错元素导致拖不动的问题。
- Android 原生悬浮面板 / 小窗 / 悬浮球新增平滑出入场与按压弹性动效。

## English

### Parallel branch switches (desktop + mobile)
- **Master power = main breaker**: turning it off immediately stops every running task (clicker / playback / recording / native overlay tasks).
- **Branch switches**: clicker, macro, script library and unified trigger each have an independent branch (central row in Settings, branch strip on each feature page). With the master on, a closed branch cannot start, hardware hotkeys are silently ignored, and buttons are dimmed. Enable only the branches you need to avoid accidental triggers.
- Switch flags sync into the native overlay service so the Java layer enforces them too; a recording stopped this way keeps its content as a draft silently.

### Multi-point cycle rounds
- New "Cycle Count (rounds)" for multi-point: `0` = infinite, `1` = one full pass over all points; synchronized between the JS engine and native `dispatchGesture`.

### Point schemes (desktop, new)
- Save a whole multi-point configuration (points + order/mode + rounds) as a named scheme; keep multiple schemes, apply with one tap (glow pulse), update in place, delete; persisted across restarts.

### Motion design expansion
- **Desktop**: global button press feedback, segmented slider animation, staggered list in/out, scheme glow pulse, breathing record LED, status text flash, fade-in window.
- **Mobile**: global ink ripples, staggered list entrance, breathing LEDs, floating ball halo & boing, branch tag pop, toast dot pop, frosted sheet backdrop.
- All motion is controlled by the "UI animations" toggle and honors `prefers-reduced-motion`.

### English UI fixes
- Hotkey chips and standalone workspace windows now retranslate properly (no more Chinese leftovers like 鼠标右键 / 置顶); 9 missing EN entries added; a new audit script verifies zero CJK leftovers in English mode.

### Downloads
| File | Platform |
|---|---|
| `huXuh_Macro_Setup_x64.exe` | Windows 10/11 x64 (installer) |
| `huXuh_Macro_Mobile_1.3.2.apk` | Android 8.0+ (also built by CI for macOS / Linux) |
