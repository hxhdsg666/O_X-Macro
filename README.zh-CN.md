# O_X Macro · 本机鼠标宏工作室

Windows 桌面自动化工具：录制鼠标/键盘操作并按原节奏回放，或直接开连点器；带脚本库、全局热键、AI 生成宏与多套主题。

> **纯本机运行**：所有数据保存在本机 JSON，不联网、不上传任何内容。
> 仅使用系统公开输入接口，**不涉及驱动级模拟、进程注入、反作弊绕过或隐藏窗口**。

[English README](README.md)

---

## 界面

顶栏画廊式导航 · 石墨「精密操作台」视觉 · 等线标题 / 微软雅黑 UI 正文 · 9 套配色 · 单键状态切换

![连点器 · 晨白](docs/screenshots/clicker-light.png)
![设置 · 暮云](docs/screenshots/settings-dark.png)

## 功能

- **连点器**：左/右/中键、按键间隔、跟随鼠标或固定坐标预设，运行中可暂停/继续
- **宏录制**：鼠标移动（可关）、点击、滚轮、可选键盘；窗口绑定或全局输入
- **回放**：速度 0.5x~5x、循环次数、轨迹重锚（回到录制起点）、后台投递
- **脚本库**：搜索、排序、改名、独立热键、复制、导入导出、三态按钮（回放/暂停/继续）
- **AI 生成宏**：接自定义 Anthropic/Gemini 兼容接口，从操作描述生成脚本（API Key 只存本机）
- **全局热键**：F8 录制、F9 回放、Esc 急停，可自定义；统一触发一键管宏与连点器
- **界面**：顶栏画廊导航（连点器 / 宏录制 / 脚本库 / AI 宏 / 设置）、精密操作台视觉 + 9 套配色、等线标题 + 微软雅黑 UI 正文 + Bahnschrift 数字、开始/停止同位单键切换、1120/900/780px 响应式断点、中英文切换、壁纸层、托盘常驻（点 ✕ 收进托盘，右下角自绘小窗可点红叉直接完全退出）；见[视觉规范](docs/design-system.md)

---

## 安装

### 方式一：安装包（推荐）

到 [Releases](https://github.com/hxhdsg666/O_X-Macro/releases) 下载对应系统的安装包：

| 文件 | 适用系统 |
|---|---|
| `O_X_Macro_Setup_x64.exe` | Windows 10/11 · 64 位 |
| `O_X_Macro_Setup_arm64.exe` | Windows 11 · ARM64（如可用） |

安装程序是自绘深色一键安装器（中 / 英文可随时在右上角切换，默认匹配系统语言），普通用户权限即可安装，不会弹 UAC：

- **安装目录**：默认 `%LOCALAPPDATA%\Programs\O_X Macro`，点「自定义设置 → 更改位置」可自选，并实时显示所需空间与磁盘可用空间
- **快捷方式**：可按需勾选创建桌面快捷方式、开始菜单快捷方式、添加到任务栏；桌面图标悬停时会显示本软件的功能介绍
- **开机自启动**：默认勾选，登录 Windows 后自动启动本程序；之后也可以在软件「设置 → 运行 → 开机自启动」随时开关（与安装程序写的是同一处注册表项）
- 勾选同意协议后点「立即安装」，完成后可直接启动程序；卸载走「设置 → 应用」或开始菜单的卸载入口，卸载时会一并清掉开机自启动项与快捷方式

用户数据独立于安装目录，卸载不会删除你的宏和设置。

**关于杀毒误报**：部分杀毒软件（含 Windows Defender）可能报毒，这是**所有 PyInstaller 打包的
Python 程序都会遇到的误报**——exe 是自带运行时的自解压包，运行时会释放 `.dll/.pyd`，行为像加壳。
源码完全开源可审计，也可用「方式二」直接从源码运行。若被拦截：在 Windows 安全中心
「保护历史记录」里选「允许设备」，或把安装目录（`%LOCALAPPDATA%\Programs\O_X Macro`）加入排除项。
本软件不联网、只写安装目录和 `%APPDATA%\O_X_Macro`，没有任何额外安装载荷。

### 方式二：源码运行

需要 Windows 10/11 + Python 3.11+（普通权限即可，无需管理员）：

```bash
git clone https://github.com/hxhdsg666/O_X-Macro.git
cd O_X-Macro
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

高分屏已处理（启动时设置 DPI `PassThrough`），125%/150% 缩放不会出现坐标漂移。

---

## 数据存储

全部写入本机，跟随当前用户：

| 内容 | 位置 |
|---|---|
| 宏脚本 | `%APPDATA%\O_X_Macro\macros\` |
| 配置 / 主题 / 语言 | `%APPDATA%\O_X_Macro\config.json` |
| 坐标预设 | `%APPDATA%\O_X_Macro\coords.json` |
| 备份 | `%APPDATA%\O_X_Macro\backups\` |

不采集、不上传任何用户数据。AI 功能只有在你主动填写接口地址和 Key 后才会联网请求该服务商。

---

## 目录结构

```
O_X-Macro/
├── main.py                  程序入口：QApplication、样式、启动画面
├── requirements.txt         运行依赖
├── app/
│   ├── __init__.py          版本信息
│   ├── boot.py              启动流程
│   ├── config.py            配置读写（合并写盘）
│   ├── i18n.py              中英文词典与翻译
│   ├── theme.py             主题
│   ├── main_window.py       主窗口 / 托盘 / 页面调度
│   ├── widgets.py           通用控件
│   ├── pages/               连点器 / AI / 宏录制 / 脚本库 / 设置 / 壁纸
│   ├── core/                录制 / 回放 / 热键 / 输入 / 备份 / AI 等引擎
│   ├── assets/              字体、图标、品牌图
│   └── skills/              AI 生成宏的提示词
└── packaging/               打包脚本与安装向导配置
```

---

## 打包

本机打 Windows 安装包（需先装 [Inno Setup 6](https://jrsoftware.org/isdl.php) 和 PyInstaller）：

```bash
pip install pyinstaller
python packaging/build.py
```

产物在 `packaging/output/`。多平台（ARM64 / macOS / Linux）由 `.github/workflows/release.yml` 在打 tag 时自动构建并上传到 Release。

---

## 已知限制

- 输入接口为系统公开 API，**对以管理员权限运行的窗口无效**；请让本程序与目标同权限运行
- 回放期间不要手动操作鼠标键盘，会和回放动作冲突
- 鼠标移动录制默认关闭，开启后事件量大，长录制建议调大采样间隔
- macOS / Linux 的全局热键与输入权限模型不同，属实验性支持

---

## 许可

MIT License — 可自由使用、修改、商用，请保留署名与声明。
