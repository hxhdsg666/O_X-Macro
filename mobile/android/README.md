# huXuh's Macro · Android 原生壳

把 `mobile/` 的移动端界面装进 WebView，并在原生层提供系统级能力：

- **悬浮球 / 悬浮控制面板**（`TYPE_ACCESSIBILITY_OVERLAY`，无需额外的悬浮窗权限）
- **无障碍全局手势**：`AccessibilityService.dispatchGesture` 执行点击 / 长按 / 滑动，用于全局连点与宏回放
- **全屏取点悬浮层**：覆盖在当前 App 上，轻触取点后把屏幕坐标回传给网页
- **全屏录制悬浮层**：捕获点击 / 长按 / 滑动的时间与相对坐标（录制时手势只画在悬浮层上，不传给下层 App）

## 文件

```
mobile/android/
├── AndroidManifest.xml
├── res/
│   ├── values/strings.xml, styles.xml
│   ├── xml/accessibility_service_config.xml
│   └── mipmap-xxhdpi/ic_launcher.png
├── java/com/huxuh/macro/
│   ├── MainActivity.java            WebView + JS Bridge（window.HXBridge）
│   └── HuXuhAccessibilityService.java  手势、连点、回放、录制、取点、悬浮球/面板、状态同步
├── build_apk.py                     不依赖 Gradle 的构建脚本（aapt2 + javac + d8 + zipalign + apksigner）
└── output/huXuh_Macro_Mobile_1.3.0.apk 构建产物（不入库）
```

## 权限

| 权限 / 组件 | 用途 |
|---|---|
| `BIND_ACCESSIBILITY_SERVICE`（service 声明） | 只有系统能绑定；提供全局手势、悬浮层、取点与录制 |
| `VIBRATE` | 触觉反馈 |
| `INTERNET` | AI 接口请求（Key 只保存在本机 WebView 存储） |

不需要 `SYSTEM_ALERT_WINDOW`：悬浮球、面板、取点层、录制层都用无障碍服务的 `TYPE_ACCESSIBILITY_OVERLAY`。

## 构建

需要：JDK 17（javac / keytool / java）、Android SDK（`platforms;android-34`、`build-tools;34.0.0`）。

脚本按以下顺序查找工具：

1. 环境变量 `HUXUH_JAVA_HOME` / `HUXUH_ANDROID_SDK`；
2. 仓库内 `design/redesign/android_tools/jdk/`（任意名称的 JDK 目录）与 `design/redesign/android_tools/sdk/`（本会话使用的临时工具链位置，已被 `.gitignore` 忽略）。

```bash
python mobile/android/build_apk.py
```

流程：把 `mobile/` 的网页资源复制到 `assets/www/` → `aapt2 compile/link` → `javac`（Java 8 字节码，classpath 为 `android.jar`）→ `d8` → 把 `classes.dex` 追加进 APK → `zipalign` → `apksigner`（首次会生成 debug.keystore）→ `apksigner verify` + `aapt2 dump badging`。

> Windows 下 `aapt2` 不能处理非 ASCII 路径（Windows 下中文、空格或特殊字符路径可能导致 aapt2 失败），所以脚本先把源码 / 资源 / 网页复制到系统临时目录 `%TEMP%\huxuh_macro_android_build`（纯 ASCII）里构建，再把 APK 拷回 `mobile/android/output/`。

产物：`mobile/android/output/huXuh_Macro_Mobile_1.3.0.apk`（约 1.2 MB）。

## 与网页的桥接

网页启动时检测 `window.HXBridge`：存在即进入原生模式（`mobile/js/native.js`）。主要方法：

- 状态：`info()`、`getState()`、`isAccessibilityEnabled()`、`openAccessibilitySettings()`
- 连点：`setClickerConfig(json)`、`startClicker(json)`、`pauseClicker()`、`resumeClicker()`、`stopClicker()`
- 取点：`pickPoint(json)`（payload `{points:[{x,y}], index:-1|n, showMarks, cx?, cy?}`；悬浮层显示已有点位圆圈+序号、可拖动准星、顶部「确认」才回传）、`viewportToScreen(x,y)`、`screenToViewport(x,y)`、`screenSize()`
- 录制：`startRecord()`、`stopRecord(save)`
- 回放：`setPlaybackScript(json)`、`startPlayback(json)`、`pausePlayback()`、`resumePlayback()`、`stopPlayback()`
- 其他：`setBallEnabled(on)`、`isBallEnabled()`、`vibrate(ms)`、`toast(msg)`、`openApp()`、`setKeepScreenOn(on)`

原生 → 网页通过 `window.HXBridgeEvent(type, data)` 推送：

- `state`：`{seq, accessibility, clicker:{running,paused,count,elapsedMs}, playback:{active,paused,idx,total,loop,name}, recording:{active,count}, ball}`，`seq` 单调递增，网页忽略旧序号，避免异步事件乱序；
- `picked`：`{x, y, w, h, index}` 绝对屏幕像素 + 目标点位序号（`index=-1` 为新增，网页归一化为 0~1）；`pickCancel`：取消取点；
- `recorded`：`{events:[...], duration}`（网页直接打开保存弹层）；
- `recordCancel`、`service {enabled}`、`resume`。

## 坐标约定

- 网页把脚本事件保存为 `0~1` 的屏幕相对坐标；
- 原生模式：`x * screenW, y * screenH` 即为 `dispatchGesture` 的绝对像素坐标；
- 网页舞台是整块屏幕的等比缩略图（`#ckFrame`），所有点位按 0~1 坐标落在缩略图内；点舞台或「全屏取点」打开系统取点悬浮层并带上候选坐标；`screenToViewport` 用于把落点画回舞台标记。

## 已知限制

- 无障碍全局手势对系统界面、输入法、安全键盘、部分游戏的反作弊层可能无效（Android 平台限制）；
- 悬浮层录制是「盲录」：手势被录制层消费，下层 App 不会响应；回放才真正发送；
- 不同厂商 ROM 对无障碍服务后台存活策略不同，可能需要允许自启动 / 关闭电池优化；
- 本仓库没有 Android 真机 / 模拟器，Java 层仅通过编译 + 打包 + 签名校验；JS 侧原生流程用 `design/redesign/mobile_test/mock_bridge.js` 模拟 `HXBridge` 做了 26 项 E2E 验证（见 `e2e-native.mjs`）；首次真机使用如遇 ROM 差异需按机型微调。
## v2 原生能力

- **小孩照片悬浮球**：`loadPhoto()` 从 `assets/www/assets/logo.jpg` 读取并圆形裁切作背景（无矩形遮挡），配合 1px 中性细边框；悬浮球面板含「AI 识别屏幕」「AI 宏」「统一触发」「急停」。
- **屏幕识别（Android 11+ / API 30+）**：`captureScreen()` 调用 `takeScreenshot(Display.DEFAULT_DISPLAY, ...)`，将 `HardwareBuffer` 拷贝为软件 `ARGB_8888` 后压缩为 JPEG base64；`collectText()` 同时提取可见控件文本、`contentDescription`、可点击标记以及归一化 `[x1,y1-x2,y2] center=(cx,cy)` 屏幕坐标边界。低于 API 30 时仅回传元素边界文字树。
- **悬浮窗 AI 宏与 AI 识别屏幕**：面板「AI 识别屏幕」自动收起面板抓屏并推 `floatAiScreen` 跳转到 AI 页列出元素与坐标；面板「AI 宏」抓屏后在当前 App 上直接弹出可聚焦的 `EditText` 悬浮输入框，提交 `floatAiMacro` 由网页按 `mobile/skills/macro.md` 生成脚本并调用 `setAiStatus` / `notifyAiResult` 回显状态，生成的脚本可直接点「回放当前脚本」执行。
- **硬件键捕获**：`onKeyEvent` 旁听音量键 / 相机键 / 耳机键等（不拦截），通过 `key` 事件推给网页完成按键绑定，以及总开关、急停、统一触发、录制 / 回放 / 停止热键和每条脚本的独立热键。
- **连点输出动作**：`outputMode` 支持 `tap` / `hold` / `double`，`holdMs` 控制按住时长。
- **多点位连点（v3）**：`clickerConfig` 增加 `points:[{x,y}]` 与 `multiMode:'sequence'|'parallel'`；`sequence` 按 1→2→… 轮流点击，`parallel` 把每个点位作为一个 `StrokeDescription` 放进同一个 `GestureDescription`，实现同一节拍同时点多个位置。
- **紧凑可缩放面板（v3）**：默认宽 212dp（176–360dp 可调），标题栏按住拖动面板位置、右下角手柄左右拖动调宽，位置与宽度写入 `SharedPreferences`（`panel_x/panel_y/panel_w`）；按钮高度 34dp、字号 11.5sp、双列布局。AI 生成完成后 `notifyAiResult` 自动重新展开面板并显示结果，方便直接点「回放当前脚本」。
- 无障碍配置开启 `flagRetrieveInteractiveWindows`、`flagIncludeNotImportantViews`、`flagRequestFilterKeyEvents` 与 `canRetrieveWindowContent=true`。

## v4 关键机制（固定签名 / 不闪小窗 / 穿透手势 / 断点续接）

- **固定签名密钥**：`build_apk.py` 使用 `mobile/android/keystore/huxuh_mobile.keystore`（持久目录，首次自动生成后永不删除；签名时复制到临时构建目录的 `sign.keystore`），`versionCode` 以 `VERSION_CODE`（当前 3）传给 `aapt2 link`。**覆盖安装同签名 APK 不会清除无障碍授权与应用数据**。
- **无障碍状态判定**：`HuXuhAccessibilityService.isServiceEnabled(ctx)` 读取系统 `ENABLED_ACCESSIBILITY_SERVICES`，`Bridge.isAccessibilityEnabled()` 返回系统真实授权状态；`getAccessibilityState()` 返回 `{enabled, connected}`。`MainActivity.runWhenServiceReady` 在服务尚未绑定时轮询等待最多 3 秒再下发开始指令，避免冷启动误跳系统设置页。
- **桥接口**：新增 `setOverlayConfig(json)`（同步小窗模式/模块/折叠/点位/脚本列表到原生并写入 `SharedPreferences` `overlay_cfg`，按 JSON 字符串去重）、`continuePlayback()`、`testTap(x,y)`、`getAccessibilityState()`、`openBatterySettings()`、`openAutostartSettings()`。JS 侧取点统一调用 `pickPoint(String json)`（`Bridge` 不做同名重载），确认后推 `pickedList {points:[{x,y}], multiMode}` 给网页一次性保存；原生小窗操作通过 `overlayCmd {action, ...}` 反向同步网页状态。
- **面板原地刷新**：`sendState()` / `refreshPanel()` 只调用 `updatePanelUi()`（按状态签名更新文本、样式与分组可见性，绝不 `removeView`/`addView`），仅在 `mode` / `modules` / `panelW` 结构键变化时重建面板结构。
- **手势穿透**：`dispatchSafe(gd, durationMs)` 在手势执行期间给面板 / 极简胶囊 / 悬浮球加 `FLAG_NOT_TOUCHABLE`（`touchTokens` 计数，`GestureResultCallback` + 兜底定时器双保险恢复），保证连点与回放手势落在下层 App 而不是悬浮控件上。
- **极简图标胶囊与折叠分组**：内部类 `IconView` 纯 `Canvas` 绘制三角、方块、暂停、急停框、展开箭头、拖拽点阵；`mode` 支持 `mini` / `compact` / `full` / `custom`；分组折叠状态持久化于 `sec_override`；底部急停常显。
- **常驻标记层与试按**：`markerView`（`FLAG_NOT_TOUCHABLE`）绘制圆圈+序号与顺序连线，`pulseMarker` 在每次连点命中时画 300ms 扩散环；取点层为单一 `Canvas` 绘制候选圆与连线，支持点空白落圈、拖圆移动、点圆选中调序删除、`试按`（临时隐藏悬浮层 320ms 真实点击下层 App 并画环）、顶部确认。
- **回原页回放与断点续接**：`startPlaybackInternal` 支持 `targetApp` + `returnToApp`（`moveTaskToFront` 优先，`getLaunchIntentForPackage` 兜底，延迟起播任务纳入 `pbRunnables` 可被急停取消）与 `startIndex`/`startLoop`（`startLoopFrom` / `scheduleFromLoop` 精确断点排程）。暂停/停止/急停写入 `pb_checkpoint`；自然播完清除断点。`canTakeScreenshot=true` 已在 `accessibility_service_config.xml` 声明。
