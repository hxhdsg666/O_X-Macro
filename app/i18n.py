# -*- coding: utf-8 -*-
"""轻量多语言：中文（默认）/ English。

覆盖用户可见的导航、页标题、常用按钮与设置项。技术文档、skill 提示词、
日志文案不翻译——那些是给模型或开发者看的，不是界面。
"""
from __future__ import annotations

from functools import lru_cache
import sys
from pathlib import Path

from . import config

# 安装向导选的语言由 Inno Setup 写进 exe 同目录的 install_lang.txt。
# 仅当用户从未在设置里选过语言（config 没有 language 键）时才采用，
# 这样「安装选中文→进去中文」，又不会覆盖老用户已有的语言选择。
_INSTALL_LANG_FILE = "install_lang.txt"


def _installer_language() -> str | None:
    """读安装向导语言标记；读不到返回 None。"""
    try:
        if getattr(sys, "frozen", False):
            exe_dir = Path(sys.executable).resolve().parent
        else:
            exe_dir = Path(__file__).resolve().parent.parent
        f = exe_dir / _INSTALL_LANG_FILE
        if not f.exists():
            return None
        raw = f.read_text("utf-8-sig", errors="ignore").strip().lower()
        if "chinese" in raw or raw == "zh" or raw.startswith("zh"):
            return ZH
        if "english" in raw or raw == "en":
            return EN
    except Exception:
        pass
    return None

ZH = "zh"
EN = "en"

# 中文原文 -> 英文。键用的是界面里实际写出的字符串。
TEXT = {
    # 导航 / 页标题
    "连点器": "Clicker", "宏录制": "Macro Recorder", "脚本库": "Script Library",
    "设置": "Settings", "AI 宏": "AI Macro", "AI 冠": "AI",
    "本地宏工作室": "Local macro studio", "工作台": "Workspace",
    "偏好": "Preferences", "本地工作台": "Local workspace",
    "节奏参数": "Pacing", "录制选项": "Recording options",
    "全选": "Select all", "全选 / 取消全选（只对当前筛选结果生效）": "Select / clear all in the current filter",
    # 侧栏这一行只有 176px 可用（标题 + 状态 + 拨动开关并排），
    # "Master Switch" 在 12px semibold 下约 82px，实测被压成
    # "Master Switc" 少了最后一个字母。这里用短词 Power，
    # 托盘菜单里再给完整说法 "Master Switch"。
    "总开关": "Power", "已开启": "ON", "已关闭": "OFF",
    "宏工作室": "MACRO STUDIO", "多功能宏": "MULTI-FUNCTION MACRO",
    "毫秒级点击引擎 · 支持随机波动与热键触发":
        "Millisecond click engine with jitter and hotkeys",
    "录制鼠标键盘操作 · 按原始节奏回放":
        "Record mouse and keyboard, replay at original timing",
    "管理本地宏脚本 · 全部存储在本机":
        "Manage local macros, all stored on this device",
    "外观、热键与运行选项": "Appearance, hotkeys and runtime options",
    "用自然语言生成宏脚本 · 结合本机环境与当前画面":
        "Generate macros from natural language using local context",
    # 窗口 / 通用
    "最小化": "Minimize", "最大化": "Maximize", "恢复窗口": "Restore",
    "退出": "Quit", "关闭": "Close", "取消": "Cancel", "确定": "OK",
    "保存": "Save", "删除": "Delete", "添加": "Add", "开始": "Start",
    "今天": "Today", "昨天": "Yesterday", "空闲": "Idle",
    "停止生成": "Stop generating", "继续生成": "Resume generating",
    "暂停生成": "Pause generating", "正在加载…": "Loading…",
    "快捷键": "Hotkeys", "回放与停止": "Play / Stop",
    "今天帮你做些什么？": "What can I do for you today?",
    "写一句想法，AI 会把它变成能直接回放的宏。":
        "Describe it in a sentence; AI turns it into a replayable macro.",
    "官方 OpenAI 接口": "Official OpenAI API",
    "可以直接输入模型名，不必先保存配置":
        "Type a model name directly; no need to save first",
    "点「获取模型」或直接输入模型名": "Fetch models or type a model name",
    "停止": "Stop", "发送": "Send", "暂停": "Pause", "继续": "Resume", "重置": "Reset",
    "正在扫描本机 Wallpaper Engine…": "Scanning local Wallpaper Engine...",
    "复制": "Copy", "重试": "Retry", "恢复": "Restore", "刷新": "Refresh",
    "选择主色": "Choose Accent Color", "自定义…": "Custom…",
    "主色调": "Accent Color", "外观": "Appearance",
    "关于": "About", "运行": "Runtime", "常规": "General",
    "壁纸引擎": "Wallpaper Engine", "提示": "Hints",
    "版本": "Version", "界面引擎": "UI Engine", "数据存储": "Storage",
    "本机 JSON · 不上传": "Local JSON · never uploaded",
    # 设置项
    "窗口置顶": "Always on Top", "面板一直压在别的窗口上":
        "Keep the panel above other windows",
    "最小化到托盘": "Minimize to Tray",
    "点最小化收回托盘，双击图标恢复窗口":
        "Minimize into system tray; double-click the icon to restore",
    "开机自启动": "Start with Windows",
    "登录 Windows 后自动启动 huXuh's Macro":
        "Launch huXuh's Macro automatically after you sign in to Windows",
    "回放后回到窗口": "Restore After Playback",
    "全局回放结束后把面板叫回来": "Bring the panel back after global playback",
    "应急恢复": "Emergency Restore", "Alt + 回车 也能随时恢复":
        "Alt + Enter also restores at any time",
    "统一触发": "Unified Trigger", "一个开始键同时管宏与连点器":
        "One start key controls both macro and clicker",
    "点击色卡即时切换": "Click a swatch to switch instantly",
    "恢复出厂设置": "Reset to Defaults",
    # 连点器
    "点击引擎": "Click Engine", "已就绪": "Ready", "未运行": "Idle",
    "点击间隔": "Click Interval", "快捷间隔": "Quick Intervals",
    "点击位置": "Click Position", "跟随鼠标": "Follow",
    "固定坐标": "Fixed", "节奏曲线": "Rhythm Curve",
    "稳定": "Steady", "越点越快": "Accelerate", "呼吸节奏": "Wave",
    "抖动幅度": "Jitter", "点击次数": "Click Count",
    "0次即为无限循环": "0 means unlimited", "启动延迟": "Start Delay",
    "留出挪开手的时间": "Time to move your hand away",
    "使用提示": "Tips", "开始点击": "Start Clicking",
    "触发与输出": "Trigger & Output", "触发键": "Trigger Key",
    "触发": "Trigger",
    "触发方式": "Trigger Mode", "输出键": "Output Key",
    "按住时长": "Hold Duration", "坐标预设": "Coordinate Presets",
    "绑定": "Bind", "按一下切换": "Toggle on press",
    "按住才连点": "Hold to click", "屏幕取点": "Pick on Screen",
    # 宏录制
    "录制": "Record", "回放": "Playback", "开始录制": "Start Recording",
    "开始回放": "Start Playback", "录制范围": "Record Scope",
    "键盘": "Keyboard", "鼠标点击": "Clicks",
    "鼠标移动": "Movement", "目标窗口": "Target Window",
    "录制键": "Record Key", "回放速度": "Playback Speed",
    "回放范围": "Playback Scope", "长按压短": "Shorten Long Press",
    "轨迹重锚": "Re-anchor Path", "全程跟随": "Follow Through",
    "循环间隙": "Loop Gap", "去除开头空白": "Trim Leading Idle",
    "循环回放": "Loop Playback", "热键": "Hotkeys", "事件流": "Event Stream",
    "清空": "Clear", "已选择": "Selected", "未选择目标": "No Target",
    # AI
    "新建会话": "New Session", "会话": "Sessions", "分析": "Analysis",
    "脚本": "Script", "思考过程": "Thinking", "模型正在思考…（展开可实时查看）":
        "Model is thinking… (expand to watch live)",
    "环境检测": "Environment", "记忆": "Memory", "输出": "Output",
    "全部": "All", "本轮用量": "This Turn", "缓存命中": "Cache Hit",
    "上下文": "Context", "用时": "Elapsed", "已完成": "Done",
    "正在生成": "Generating", "已停止": "Stopped", "已暂停": "Paused",
    "存为脚本": "Save as Script", "载入编辑": "Load for Editing",
    "生成结果": "Generated Result", "确认并发送": "Confirm & Send",
    "读取窗口信息": "Read Window Info",

    # 自动补全的界面词条（覆盖设置/壁纸/宏/连点器各页）
    '高级': 'Advanced',
    '界面语言': 'Language',
    '显示语言': 'Display Language',
    '作用范围': 'Scope',
    '触发键位': 'Trigger Key',
    '输出键位': 'Output Key',
    '允许键位冲突': 'Allow Key Conflicts',
    '导入': 'Import',
    '导出': 'Export',
    '应用': 'Apply',
    '套用': 'Apply',
    '插入': 'Insert',
    '移除': 'Remove',
    '左': 'Left',
    '右': 'Right',
    '慢': 'Slow',
    '空闲': 'Idle',
    '名称': 'Name',
    '轮播': 'Carousel',
    '壁纸库': 'Wallpaper Library',
    '本机 Wallpaper Engine': 'Local Wallpaper Engine',
    '启用壁纸': 'Enable Wallpaper',
    '循环播放': 'Loop Playback',
    '静音': 'Mute',
    '音量': 'Volume',
    '亮度': 'Brightness',
    '对比度': 'Contrast',
    '饱和度': 'Saturation',
    '模糊': 'Blur',
    '播放': 'Play',
    '播放倍速': 'Playback Rate',
    '帧率上限': 'FPS Cap',
    '启动暂停': 'Start Paused',
    '幻灯片间隔': 'Slide Interval',
    '切换动画': 'Transition',
    '过场效果': 'Transition Effect',
    '过场时长': 'Transition Duration',
    '对话区薄纱': 'Chat Veil',
    '遮罩浓度': 'Scrim',
    '卡片描边浓度': 'Card Border',
    '边框强度': 'Border Strength',
    '填充方式': 'Fit Mode',
    '铺满': 'Fill',
    '完整显示': 'Fit',
    '拉伸': 'Stretch',
    '水平镜像': 'Horizontal Flip',
    '切换间隔': 'Switch Interval',
    '随机顺序': 'Shuffle',
    '按顺序在壁纸库里切换': 'Switch in library order',
    '自动轮播': 'Auto Rotate',
    '暂停策略': 'Pause Policy',
    '遮挡暂停': 'Pause on Occlusion',
    '失焦暂停': 'Pause on Blur',
    '电池暂停': 'Pause on Battery',
    '边缘兼容': 'Edge Compatibility',
    '其它': 'Other',
    '画面比例': 'Aspect Ratio',
    '游戏分辨率': 'Game Resolution',
    '游戏内灵敏度': 'In-game Sensitivity',
    '游戏窗口区域': 'Game Window Region',
    '屏幕分辨率': 'Screen Resolution',
    '当前窗口': 'Foreground Window',
    '压枪转向': 'Recoil Compensation',
    '自动同步到 AI 记忆': 'Sync to AI Memory',
    '给内容区再盖一层半透明': 'Overlay a veil on the chat area',
    '关掉时各页仍用自己的热键': 'Each page keeps its own hotkeys when off',
    '全部 = 宏 + 连点器': 'All = Macro + Clicker',
    '中文为默认；英文便于 GitHub 上交流': 'Chinese by default; English for GitHub',
    '今天帮你做些什么？写一句想法，AI 会把它变成能直接回放的宏。': 'What can I do for you? Describe it and AI turns it into a replayable macro.',
    '今天帮你做些什么？@ 添加上下文，/ 调用技能与指令': 'What can I do? @ add context, / run a skill',
    '双击托盘图标恢复窗口': 'Double-click tray icon to restore',
    '已最小化到托盘': 'Minimized to tray',
    '双击托盘图标可恢复窗口': 'Double-click the tray icon to restore',
    '点击即可完全退出': 'Click to quit completely',
    '点击即可完全退出，结束整个程序': 'Click to quit completely and exit the app',
    '多开与实例': 'Multi-instance',
    '多开实例': 'Instance',
    '默认单实例 · 需要时显式多开': 'Single instance by default · spawn explicitly when needed',
    '当前实例': 'Current instance',
    '独立配置目录；配置、脚本、备份互不影响': 'Separate profile: settings, scripts and backups stay isolated',
    '主实例': 'Main instance',
    '运行中': 'Running',
    '刷新': 'Refresh',
    '正在监听的实例（命名管道实时检测）': 'Active instances (named pipe detection)',
    '打开新实例': 'Open new instance',
    '＋ 打开新实例': '＋ Open new instance',
    '新窗口独立配置，默认不抢全局热键': 'Separate profile; global hotkeys off by default',
    '本实例响应全局热键': 'Enable global hotkeys for this instance',
    '默认关闭；开启后与主实例同时响应同一组热键': 'Off by default; when on, shares hotkeys with the main instance',
    '再次打开程序只会唤起当前窗口，不会多开；开机自启动由主实例管理。': 'Launching again only restores this window; startup is managed by the main instance.',
    '点右上角 ✕ 或最小化都收进托盘，右下角小窗点红叉即可完全退出': 'Minimize or press ✕ to hide to tray; click the red ✕ in the corner hint to quit completely',
    '独立窗口': 'Detach window',
    '收回窗口': 'Reattach',
    '收回主窗': 'Reattach',
    '该页面已在独立窗口打开': 'This page is open in a separate window',
    '把当前页收回主窗口': 'Move this page back into the main window',
    '把当前功能页拆成独立窗口（也可双击顶栏导航项）': 'Open this page in its own window (or double-click a top nav item)',
    '多开': 'Multi-open',
    '新建': 'New',
    '关闭窗口': 'Close',
    '关闭全部多开窗口': 'Close all extra windows',
    '空闲': 'Idle',
    '独立运行 · 全局热键由主窗管理': 'Independent · global hotkeys stay with main window',
    '连点中…': 'Clicking…',
    '录制中…': 'Recording…',
    '回放中…': 'Playing…',
    '点击关闭该窗口': 'Click to close this window',
    '全部置顶 / 取消置顶': 'Pin all / unpin all',
    '托盘提示小窗': 'Tray hint popup',
    '最小化时右下角提示，红叉点一下即可完全退出': 'Bottom-right hint on minimize; click red ✕ to quit completely',
    '提示显示时长': 'Hint display time',
    '无人操作时自动收起，单位秒；鼠标移开后快速收起': 'Auto-hide after this many seconds (s); hides sooner after mouse leaves',

    # 全界面词条补全
    '0 = 不限制': '0 = unlimited',
    '0 = 按壁纸库设置': '0 = use library setting',
    '0 = 无间隔': '0 = no gap',
    '0 = 瞬按': '0 = instant tap',
    '0 = 静音 · 拖动可试听': '0 = mute · drag to preview',
    'huXuh\'s Macro': 'huXuh\'s Macro',
    'huXuh\'s Macro · AI': 'huXuh\'s Macro · AI',
    '↥ 导出预设': 'Export Preset',
    '↧ 导入预设': 'Import Preset',
    '↺ 恢复隐藏': 'Restore Hidden',
    '⊞  常规': 'General',
    '⋯ 指定目录': 'Custom Folder',
    '⌕ 扫描本机': 'Scan Local',
    '⌫ 清除当前': 'Clear Current',
    '⏸ 暂停': 'Pause',
    '▤  壁纸库': 'Library',
    '▧  壁纸引擎': 'Wallpaper Engine',
    '◐ 隐藏': 'Hide',
    '◑  外观': 'Appearance',
    '⚙  高级': 'Advanced',
    '✓ 设为当前': 'Set as Current',
    '✕ 移除': 'Remove',
    '✦  效果': 'Effects',
    '一直重复，直到停止': 'Repeat until stopped',
    '任何时候都能停': 'Stop anytime',
    '使用电池时暂停': 'Pause on Battery',
    '保存修正到记忆': 'Save Fix to Memory',
    '保存到脚本库': 'Save to Library',
    '保存在本机 · 可多套切换': 'Stored locally · multiple profiles',
    '保存配置': 'Save Config',
    '停止键': 'Stop Key',
    '全部的范围不能用左键': 'All scope cannot use left button',
    '共 6 张可用': '6 available',
    '兼容无边框与多显示器': 'Frameless & multi-monitor compatible',
    '再按一次结束': 'Press again to stop',
    '切 / 淡 / 滑': 'Cut / Fade / Slide',
    '切到「固定坐标」后可套用': 'Switch to Fixed Position to apply',
    '切到别的程序时暂停': 'Pause when switching apps',
    '切换后界面立即重建': 'Rebuild UI after switch',
    '列表': 'List',
    '删除选中': 'Delete Selected',
    '取消选择': 'Clear Selection',
    '只在滑动过场下生效': 'Only applies to slide transition',
    '只影响显示，不改动壁纸文件': 'Display only, files unchanged',
    '只播当前这张，播完从头继续（不切下一张）': 'Loop current only (no next wallpaper)',
    '启动时先暂停，不自动播放': 'Start paused',
    '启用统一触发': 'Enable Unified Trigger',
    '回放 / 停止': 'Playback / Stop',
    '回放 / 录制时怎么提醒你 · 每项都能单独关': 'Playback & record notifications',
    '回放中移动鼠标，后续动作跟着新位置继续': 'Move mouse during playback to re-anchor',
    '回放前指针归位到脚本起点，保证起点一致': 'Reset cursor to script origin before playback',
    '回放当前脚本': 'Play Current Script',
    '回放时在窗口标题显示百分比': 'Show progress in window title',
    '回放浮条': 'Playback HUD',
    '回放说明': 'Playback Notes',
    '回放键': 'Playback Key',
    '图片 / GIF / 视频只存在本机，不会上传': 'Images / GIF / video stay local',
    '仅存本机，不会上传': 'Local only, never uploaded',
    '填充与镜像': 'Fit & Mirror',
    '壁纸不透明度': 'Wallpaper Opacity',
    '壁纸模糊': 'Wallpaper Blur',
    '声音': 'Audio',
    '宏工具箱 · 校验 / 变速 / 插入动作': 'Macro toolkit · verify / speed / insert',
    '实际频率': 'Actual Rate',
    '导出选中': 'Export Selected',
    '屏幕顶部显示「等待开始 / 录制中」': 'Show "Waiting / Recording" on top',
    '展开修正': 'Edit Details',
    '左键按下  (960, 540)': 'Left Down (960, 540)',
    '已注入上下文 · 6 项': 'Context injected · 6 items',
    '已点击': 'Clicked',
    '带上当前屏幕': 'Include screen',
    '应用编辑': 'Apply Edit',
    '开启轮播': 'Enable Rotation',
    '开始录制后，这里会逐条列出按键与鼠标落点': 'Events appear here after recording starts',
    '开始连点': 'Start Clicking',
    '录制 / 开始': 'Record / Start',
    '录制和回放都能用': 'Works for record & playback',
    '录制库': 'Recordings',
    '录制时生效': 'Recording only',
    '录制浮条': 'Record HUD',
    '慢 / 中 / 快': 'Slow / Med / Fast',
    '打开打乱顺序，关闭按添加顺序': 'Shuffle on; off uses added order',
    '把此刻画面发给模型判断按钮位置': 'Send current screen for button detection',
    '把画面左右翻转': 'Flip screen horizontally',
    '按住接着': 'Hold to Continue',
    '按住松手后怎么办': 'On Release',
    '按住续接': 'Hold & Resume',
    '按住过久的按键压成一次短点，所有键通用': 'Compress long holds into a tap',
    '按住重来': 'Hold to Restart',
    '按间隔顺序切换；只有一张时不转': 'Rotate by interval; skip when one',
    '接口地址': 'API URL',
    '接口配置': 'API Config',
    '提示音与音量': 'Sound & Volume',
    '撤销修正': 'Undo Fix',
    '操作系统': 'OS',
    '效果预览': 'Preview',
    '文件夹': 'Folder',
    '文件资源管理器': 'File Explorer',
    '更新原脚本（另存默认不覆盖原脚本）': 'Update original (Save As keeps original)',
    '最近': 'Recent',
    '服务商': 'Provider',
    '松手后怎么办': 'On Release',
    '标题栏进度': 'Title Progress',
    '校验': 'Verify',
    '模型已响应，正在整理动作': 'Model responded, formatting actions',
    '正在读取本机环境与上下文': 'Reading local environment & context',
    '每张停留多久': 'Seconds per wallpaper',
    '测试延迟': 'Test Latency',
    '淡入淡出': 'Fade',
    '滑动': 'Slide',
    '滑动方向': 'Slide Direction',
    '点一行选中，再点右侧「选择」把它带到宏页面': 'Select a row, then click Choose',
    '电脑环境检测': 'PC Environment',
    '省电与避免打扰': 'Power & Quiet',
    '确认后保存到脚本库': 'Save to library on confirm',
    '确认要用这些键时打开，之后只提醒不拦截': 'Warn only after confirming keys',
    '窗口被挡住时暂停播放': 'Pause when occluded',
    '系统版本': 'System Version',
    '紧急停止': 'Emergency Stop',
    '脚本内容（可直接修改）': 'Script (editable)',
    '自动找 Steam 创意工坊 / WE 项目，只读扫描': 'Auto-find Steam Workshop / WE projects (read-only)',
    '只读扫描本机 Steam / WE 项目': 'Read-only scan of local Steam / WE projects',
    '获取模型': 'Fetch Models',
    '虚化壁纸本身': 'Blur Wallpaper',
    '虚拟桌面': 'Virtual Desktop',
    '视频与 GIF 的播放控制': 'Video & GIF playback',
    '视频壁纸的音轨可以按需开启': 'Enable video audio track',
    '记忆与偏好': 'Memory',
    '跳过第一个动作前的等待': 'Skip leading idle',
    '轮播换壁纸时的过场': 'Rotation transition',
    '输出：全部': 'Output: All',
    '运行时长': 'Uptime',
    '还没扫描。点「扫描本机」找已安装的壁纸。': 'Not scanned. Click Scan Local.',
    '还没有事件': 'No events yet',
    '还没选目标': 'No target selected',
    '选中一张壁纸，这里显示完整名称与来源': 'Select a wallpaper to see its name and source',
    '部分壁纸本身没有音轨，开启后也可能无声': 'Some wallpapers have no audio',
    '配置档案': 'Profiles',
    '重新检测': 'Recheck',
    '选择检测窗口': 'Select Window to Detect',
    '选择窗口': 'Pick Window',
    '铺满会裁切，完整显示会留边': 'Fill crops; Fit keeps borders',
    '键盘与鼠标按键都能绑': 'Keyboard & mouse keys can bind',
    '高级设置': 'Advanced',
    '默认关闭，不挡你要点的东西': 'Off by default to avoid blocking',
    '默认静音，取消后按下面的音量播放': 'Muted by default',
    '鼠标侧键 2': 'Mouse Side 2',
    '鼠标右键': 'Right Click',
    '鼠标左键': 'Left Click',
    '左 Alt': 'L Alt', '右 Alt': 'R Alt',
    '左 Ctrl': 'L Ctrl', '右 Ctrl': 'R Ctrl',
    '左 Shift': 'L Shift', '右 Shift': 'R Shift',
    '左 Win': 'L Win', '右 Win': 'R Win',
    '置顶': 'Pin', '取消置顶': 'Unpin',
    '鼠标速度': 'Mouse Speed',
    '＋  新建会话': 'New Session',
    '＋ 加入壁纸库': 'Add to Library',
    '＋ 屏幕取点': 'Pick on Screen',
    '＋ 新建': 'New',
    '＋ 添加文件': 'Add Files',
    '＋ 添加文件夹': 'Add Folder',

    # 末轮补全
    '0% 全透明，100% 完全显示': '0% transparent, 100% opaque',
    '0% 壁纸全透，100% 完全遮住': '0% wallpaper visible, 100% fully covered',
    '0% 灰度，100% 原样': '0% grayscale, 100% original',
    '100% 原样': '100% original',
    '50% 减半，150% 增亮': '50% darker, 150% brighter',
    '上': 'Up',
    '下': 'Down',
    '中': 'Middle',
    '中文': 'Chinese',
    '事件': 'Event',
    '本轮用量': 'This Turn',
    '输入': 'Input',
    '输出': 'Output',
    '估算': 'Estimated',
    '用时': 'Elapsed',
    '轮': 'turns',
    '步': 'steps',
    '上下文': 'Context',
    '缓存命中': 'Cache Hit',

    # 主题名与选项
    '石墨': 'Graphite', '深海': 'Navy', '磷光': 'Phosphor', '赤陶': 'Terracotta',
    '琥珀': 'Amber', '铝灰': 'Alloy', '蓝图': 'Blueprint', '军绿': 'Field', '岩灰': 'Slate',
    '初雪': 'Snow',
    '开键': 'Start Key',
    '切换': 'Toggle',
    '关着的时候各页仍用自己的热键；打开后这一个键接管所选范围，按 Alt + 回车 可恢复上一次备份。': 'When off, each page uses its own hotkey; when on, this key takes over the selected scope. Alt+Enter restores the last backup.',
    # 基础词（这些是之前几轮批量插入时漏掉的高频词）
    # 事件流 / 状态词（英文模式下这些词出现在列表和状态条里）
    '按下': 'Down', '松开': 'Up', '滚轮': 'Wheel', '相对': 'Relative',
    '左键': 'Left Click', '右键': 'Right Click', '中键': 'Middle Click',
    '侧键1': 'Side 1', '侧键2': 'Side 2',
    '目标': 'Target', '程序': 'App', '待回放': 'Ready', '等待开始': 'Waiting',
    '录制中': 'Recording', '回放中': 'Playing', '已保存': 'Saved',
    '应用编辑': 'Apply Edit',
    '移动': 'Move', '次': 'x', '坐标 1': 'Point 1', '屏幕': 'Screen',
    '速度': 'Speed', '新建': 'New', '编辑': 'Edit', '功能': 'Features',
    '模型': 'Model', '开始键': 'Start Key', '时长': 'Duration',
    '时间': 'Time', '操作': 'Action', '鼠标': 'Mouse', '循环': 'Loop',
    '载入': 'Load', '快': 'Fast', '秒': 'sec', '选择': 'Choose',
    '查看': 'View', '管理': 'Manage', '文件夹': 'Folder',
    '导入': 'Import', '导出': 'Export',

    # ---- 下拉框 / 组合框里的固定条目 ----
    # 这些是 addItem() 写死的条目，_translate_tree 逐条查词典，
    # 词条缺了就整条留在中文（英文模式下拉框里一片「插入动作…」「自由模式」）。
    '默认配置': 'Default Profile',
    '自由模式': 'Free Mode',
    '国际服务': 'International',
    '国内服务': 'China',
    '本地服务': 'Local',
    '其它模型': 'Other Models',
    '⚙ 配置自定义模型': '⚙ Configure Custom Model',
    '新建独立会话': 'New Session',
    '插入动作…': 'Insert Action…',
    '左键单击': 'Left Click',
    '右键单击': 'Right Click',
    '双击': 'Double Click',
    '长按左键': 'Hold Left Button',
    '长按右键开镜': 'Hold Right Button (ADS)',
    '长按 W 一秒': 'Hold W for 1s',
    '连点五次': 'Click 5 Times',
    '滚轮下 3 格': 'Scroll Down 3',
    '按 Enter': 'Press Enter',
    '组合键 Ctrl+S': 'Hotkey Ctrl+S',
    '切到 Chrome': 'Switch to Chrome',
    '瞄准压枪片段': 'Aim Recoil Snippet',
    '4:3 游戏点击': '4:3 Game Click',
    'Ollama（本地）': 'Ollama (Local)',
    'LM Studio（本地）': 'LM Studio (Local)',
    '月之暗面 Kimi': 'Moonshot Kimi',
    '智谱 GLM': 'Zhipu GLM',
    '阿里通义千问': 'Alibaba Qwen',
    '火山方舟 · 豆包': 'Volcano Ark · Doubao',
    '硅基流动': 'SiliconFlow',
    # providers.py 里的名字是「自定义 · xxx 兼容」，不是 Custom 开头 ——
    # 之前词条写成了 'Custom · …'，整句精确匹配命中不了，
    # 走分段后只把「自定义」换成 Custom，剩下「Anthropic 兼容」留在中文。
    '自定义 · Anthropic 兼容': 'Custom · Anthropic-compatible',
    '自定义 · Gemini 兼容': 'Custom · Gemini-compatible',
    'Custom · Anthropic 兼容': 'Custom · Anthropic-compatible',
    'Custom · Gemini 兼容': 'Custom · Gemini-compatible',
    # 分组标题是 f"── {组名} ──" 拼出来的，词条要带分隔符才能整句命中
    '── 国际服务 ──': '── International ──',
    '── 国内服务 ──': '── China ──',
    '── 本地服务 ──': '── Local ──',
    '── 其它模型 ──': '── Other Models ──',
    # 总开关关闭时所有「开始」入口的统一拦截图（power.blocked_reason）。
    # 之前只有「所有开始键暂停」那条进了词典，这条漏了，
    # 英文模式下按开始键弹出来的提示是整句中文。
    '总开关已关闭 · 按 F5 或点右上角「总开关」再开始':
        'Power is off · press F5 or click Power (top right) to start',
    # 托盘右键菜单
    '显示主窗口': 'Show Window',
    '恢复窗口': 'Restore Window',
    '退出程序': 'Quit',
    '界面语言': 'Language',
    '键盘与鼠标按键都能绑': 'Bind keyboard or mouse keys',
    '已锁定': 'Locked',
    '还没有预设': 'No presets yet',
    '点下面的「屏幕取点」，去屏幕上点一个位置': 'Use Pick Point below to choose a location on screen',

    # ---- 急停改绑 / 总开关与急停右下角提示 / 预览展开收起 ----
    '急停键': 'Emergency Stop',
    '急停键位': 'Emergency Stop Hotkey',
    '绑定急停键': 'Bind emergency stop key',
    '按下立即急停所有任务；按 Esc 可直接绑回 Esc':
        'Press to emergency-stop everything; press Esc to bind Esc directly',
    '全局立即急停所有宏与连点任务，默认 Esc，可改绑':
        'Stop all macros and auto-clicking anywhere; default Esc, rebindable',
    '取消绑定': 'Cancel Binding',
    '支持键盘与鼠标键 · Esc 作为绑定键，取消请点下方按钮':
        'Keyboard & mouse supported · Esc binds as a key; use button below to cancel',
    '总开关提示': 'Power Switch Hint',
    '切换总开关时在屏幕右下角弹出提示小窗，与最小化提示同款':
        'Show a bottom-right card when toggling Power, same style as the minimize hint',
    '急停提示': 'Emergency Stop Hint',
    '按急停键停下任务时在屏幕右下角弹出已急停提示，不抢焦点':
        "Show a bottom-right 'Stopped' card when tasks are halted; never steals focus",
    '最小化 / 总开关 / 急停提示共用；无人操作自动收起，移开鼠标快速收起':
        'Shared by minimize / Power / emergency stop hints; auto-hides, hides fast on mouse leave',
    '打开后可以把任意键绑到多个功能上；急停键仍受保护，不能被其它功能占用':
        'Allow binding the same key to multiple actions; emergency stop key stays protected',
    '已允许键位冲突：撞键不再拦截，全局急停键仍受保护':
        "Key conflicts allowed: duplicate keys won't be blocked, emergency stop stays protected",
    '总开关已关闭': 'Power Turned Off',
    '总开关已开启': 'Power Turned On',
    '所有开始键暂停，停止键仍可用': 'All start keys are paused; stop keys still work',
    '开始键恢复可用': 'Start keys are active again',
    '已急停': 'Emergency Stopped',
    '宏录制任务': 'Macro recording',
    '宏回放任务': 'Macro playback',
    '脚本库回放': 'Script playback',
    '自动连点': 'Auto-clicker',
    '全部运行任务': 'all running tasks',
    '关闭提示': 'Close',
    '关闭这条提示（不会退出软件）': 'Close this notice (does not quit the app)',
    '鼠标中键': 'Middle Click',
    '鼠标侧键 1': 'Mouse Side 1',
    '鼠标侧键 2': 'Mouse Side 2',
    '空格': 'Space',
    '回车': 'Enter',
    '退格': 'Backspace',
    '收起预览 · 只看前 10 条': 'Collapse · Show first 10',
    '点击收起预览，只看前 10 条': 'Collapse and show only the first 10 events',
    '点击展开查看全部事件，在框内上下滚动查看':
        'Click to show all events; scroll up and down inside this list',
    '录制、回放都能立刻中断（按 Esc 可绑回 Esc）':
        'Interrupt recording or playback instantly (press Esc to bind Esc)',
}

# 英文模式下的窗口标题映射
TITLE = {
    "连点器": "Clicker", "宏录制": "Macro Recorder", "脚本库": "Script Library",
    "设置": "Settings", "AI 宏": "AI Macro",
}

# ---------------------------------------------------------------------------
# 动态句子模板
# ---------------------------------------------------------------------------
# 界面里大量文案是 f-string 拼出来的（「已保存：xxx · 正在跳到脚本库」），
# 只靠整句词典永远补不完。这里按「结构」匹配：中文侧用 {*} 代表任意填入值，
# 英文侧用 {0} {1} 按出现顺序接收这些值。
#
# 例：{"目标 {*} · 按 <b>{*}</b> 进入待命，再按一次才开始录制":
#      "Target {0} · press <b>{1}</b> to arm, press again to record"}
PHRASES = {
    # ---- 坐标预设状态行（全角括号曾导致英文模式下只翻出半句）----
    "● 已锁定 {*}（{*}, {*}）": "● Locked {0} ({1}, {2})",
    # ---- 目标窗口回放准备错误（找不到窗口时禁止静默全局乱打）----
    "找不到目标窗口「{*}」，已取消回放，避免误操作当前前台软件。请打开目标窗口或重新选择目标。":
        "Target window '{0}' not found. Playback cancelled to avoid clicking the wrong app. Open the target or pick another window.",
    "目标窗口「{*}」已关闭，回放已停止。":
        "Target window '{0}' was closed. Playback stopped.",
    "目标窗口「{*}」未能切到前台，已取消回放。若对方以管理员身份运行，请右键「以管理员身份运行」本软件后重试。":
        "Could not bring '{0}' to foreground. Playback cancelled. If it runs as admin, run this app as admin too.",
    "回放前焦点被其它弹窗抢占，已取消本次回放。":
        "Focus was taken by another popup before playback; playback cancelled.",
    # ---- 通用 / 主窗 ----
    "已完成 · 用时 {*}": "Done · {0}",
    "已缓存 {*} 个模型，点右侧箭头选择": "{0} models cached; pick one from the list",
    "已恢复到 {*} 的配置": "Restored config from {0}",
    "{*} · 双击恢复": "{0} · double-click to restore",
    "已保存：{*} · 正在跳到脚本库": "Saved: {0} · opening Script Library",
    "已保存 · {*}": "Saved · {0}",
    "正在录制 · {*}": "Recording · {0}",
    "已选点  ({*}, {*})": "Picked point  ({0}, {1})",
    "已保存 · {*} · {*} · {*} 事件": "Saved · {0} · {1} · {2} events",
    "已重试模型请求 ({*}/{*}) · {*}s": "Retrying model request ({0}/{1}) · {2}s",

    # ---- 宏录制：提示行 ----
    "再按一次 {*} 才开始录制": "Press {0} again to start recording",
    "■ {*} · 用时 {*}s": "■ {0} · {1}s elapsed",
    "按 {*} 停止并保存": "Press {0} to stop and save",
    "已暂停 · 再按 {*} 继续": "Paused · press {0} to resume",
    "点「开始录制」先选目标窗口，选好后按 <b>{*}</b> 才开始抓取":
        "Click Start Recording and pick a window, then press <b>{0}</b> to capture",
    "目标 {*} · 按 <b>{*}</b> 进入待命，再按一次才开始录制":
        "Target {0} · press <b>{1}</b> to arm, press again to record",
    "<b>现在还没有开始录制</b> —— 按 <b>{*}</b> 开始，{*} 或点顶部提示条取消":
        "<b>Not recording yet</b> — press <b>{0}</b> to start, {1} or the top banner to cancel",
    "按 <b>{*}</b> 停止并保存 · {*} 立即中断":
        "Press <b>{0}</b> to stop and save · {1} to abort",
    "回放中 · 再按一次 <b>{*}</b> 停止，或按 {*} / 点顶部提示条":
        "Playing · press <b>{0}</b> again to stop, or {1} / the top banner",
    "回放中 · 松开 <b>{*}</b> 暂停，再按接着放（{*} 彻底停）":
        "Playing · release <b>{0}</b> to pause, press again to resume ({1} stops)",
    "回放中 · 松开 <b>{*}</b> 从头再来（{*} 也能停）":
        "Playing · release <b>{0}</b> to restart ({1} also stops)",
    "已停在断点 · 再按 <b>{*}</b> 接着回放，按 {*} 彻底结束":
        "Paused at breakpoint · press <b>{0}</b> to resume, {1} to end",
    "松手停在断点 · 再按 <b>{*}</b> 接着回放，按 {*} 彻底结束":
        "Released at breakpoint · press <b>{0}</b> to resume, {1} to end",
    "已停止 · 进度停在 {*}%，再按开始会从头回放":
        "Stopped at {0}% · Start replays from the beginning",
    "已选好 <b>{*}</b> —— 把速度、间隙、循环调成你要的，然后{*}，或点右边的「开始回放」":
        "Selected <b>{0}</b> — tune speed, gap and loop, then {1}, or click Start Playback",
    "已取消选择，到脚本库挑一个或自己录一段":
        "Selection cancelled. Pick one in Script Library or record a new macro",
    "没有选到脚本，回脚本库再挑一个":
        "No script selected. Choose one in Script Library",
    "已取消，没有录任何东西": "Cancelled; nothing was recorded",
    "正在回放，先按停止": "Playing back — stop it first",
    "先结束录制再回放": "Stop recording before playback",
    "还没有可回放的脚本，先选一个": "No script to play yet — choose one first",
    "录制范围全是关的，至少开一项": "All record scopes are off — enable at least one",
    "回放范围全是关的，至少留一项": "All playback scopes are off — keep at least one",
    "这次没有抓到任何操作，检查一下录制范围":
        "No actions captured — check the record scope",

    # ---- 宏录制：事件流 ----
    "脚本预览 · {*}": "Script preview · {0}",
    "…… 还有 {*} 条": "… {0} more",
    "{*} 条": "{0} events",
    "相对 ({*}, {*})": "Relative ({0}, {1})",
    "还没有事件": "No events yet",
    "开始录制后，这里会逐条列出按键与鼠标落点":
        "Events appear here after recording starts",
    "还没有脚本": "No script yet",
    "到脚本库挑一个，或先录一段": "Pick one in Script Library or record a new macro",
    "已清空": "Cleared",
    "想看回来就点右上角「预览」，选脚本或开始录制也会重新填上":
        "Click Preview at top-right to bring it back; choosing a script also refills it",

    # ---- 宏录制：按钮 / 状态 ----
    "正在等待录制键…": "Waiting for record key…",
    "停止回放": "Stop Playback",
    "接着回放": "Resume Playback",
    "先选一个脚本": "Choose a script first",
    "预览": "Preview",
    "更换": "Change",
    "应用全局": "Global",
    "目标已设为 {*}": "Target set to {0}",
    "目标：{*}": "Target: {0}",
    "目标：{*} · 再按一次录制键才开始": "Target: {0} · press record again to start",
    "按住 {*} 回放，松手从头": "Hold {0} to play; release to restart",
    "按住 {*} 回放，松手暂停、再按接着放": "Hold {0} to play; release to pause, press to resume",
    "按一下 {*} 开始，再按一下停止": "Press {0} to start, press again to stop",
    "已选好 {*} · 点「开始回放」才开跑": "Selected {0} · click Start Playback to run",
    "事件流已清空，从当前时刻重新计时": "Event stream cleared; timing restarts now",
    "先选一个脚本，或录一段": "Choose a script or record a new macro",

    # ---- 脚本库 ----
    "搜索名称 / 应用": "Search name / app",
    "已选 {*} 条 · 可批量导出 / 删除": "{0} selected · export / delete in bulk",
    "已选 {*} 条": "{0} selected",
    "已选 0 条": "0 selected",
    "已导出 {*} 条录制": "Exported {0} recordings",
    "已删除 {*} 条": "Deleted {0}",
    "导出失败：{*}": "Export failed: {0}",
    "回放启动失败：{*}": "Playback failed to start: {0}",
    "目标窗口没找到，本次走全局输入": "Target window not found; using global input",
    "这条录制没有事件": "This recording has no events",
    "已复制一份": "Duplicated",
    "已保存修改": "Changes saved",
    "已删除": "Deleted",
    "编辑录制": "Edit Recording",
    "改名，或者给它绑一个「按一下就回放」的独立热键":
        "Rename it, or bind a dedicated one-press hotkey",
    "建议用 F 键或鼠标侧键 —— 字母键会在你打字时被误触发":
        "Prefer F-keys or mouse side buttons — letter keys fire while typing",
    "复制一份": "Duplicate",
    "未绑定": "Not bound",
    "清除": "Clear",
    "去录一段": "Record One",
    "全选 / 取消全选（只对当前筛选结果生效）":
        "Select all / none (current filter only)",
    "勾选后可批量导出 / 删除": "Tick to export / delete in bulk",
    "共 0 条 · 本地保存": "0 total · stored locally",

    # ---- 连点器 ----
    "还没有预设": "No presets yet",
    "点下面的「屏幕取点」，去屏幕上点一个位置":
        "Click Pick on Screen below to pick a point",
    "取消套用": "Unapply",
    "用这个坐标作为点击位置": "Use this point as click position",
    "删除这个预设": "Delete this preset",
    "取消使用这个坐标，回到跟随鼠标": "Stop using this point; follow cursor again",
    "点击位置跟随当前鼠标指针": "Click follows the current cursor",
    "固定在下方套用的坐标上点击，需先选一个预设":
        "Click at the applied point below; choose a preset first",
    "在屏幕上点一个位置，保存为新的坐标预设":
        "Pick a point on screen and save it as a preset",
    "连点器会把左键当作输出反复按下，和你的正常点击混在一起；一旦点得太快，可能连「停止」都点不到。":
        "The clicker will press the left button repeatedly and mix with your normal clicks; if it clicks too fast you may not even be able to hit Stop.",

    # ---- 点位方案 ----
    "点位方案": "Point Schemes",
    "方案": "Scheme",
    "保存点位方案": "Save Point Scheme",
    "＋ 存为方案": "＋ Save Scheme",
    "更新方案": "Update Scheme",
    "已套用方案": "Applied scheme",
    "已保存方案": "Scheme saved",
    "已更新方案": "Scheme updated",
    "保存整套点位与循环设置，随时一键套用":
        "Save whole point sets with their cycle settings; apply one back anytime",
    "还没有方案：调好点位后点「＋ 存为方案」保存一套，随时套用":
        "No schemes yet: set up your points, then tap 「＋ Save Scheme」 to save a set you can reuse anytime",
    "保存当前点位与循环设置为一个新的方案":
        "Save the current points and cycle settings as a new scheme",
    "把当前点位与循环设置写回套用的方案":
        "Write the current points and cycle settings back to the applied scheme",
    "套用这套方案（点位、顺序与循环次数一起恢复）":
        "Apply this scheme (restores points, order and cycle count)",
    "取消套用这个方案，点位保持不变": "Unapply this scheme; points stay unchanged",
    "删除这个方案": "Delete this scheme",
    "先套用一个方案，再点「更新方案」把当前点位写回去":
        "Apply a scheme first, then tap 「Update Scheme」 to write the current points back",
    "当前没有点位，无法更新方案": "No points to write back",
    "还没有点位，先「＋ 屏幕取点」添加再保存方案":
        "No points yet — pick points on screen first, then save a scheme",

    # ---- 聊天 / AI ----
    "已注入上下文 · {*} 项": "Context injected · {0} items",
    "确认这次动作作用到哪": "Choose where these actions apply",
    "游戏画面": "Game screen",
    "分辨率 如 1280x960": "Resolution, e.g. 1280x960",
    "补充需求（可选）：例如 4:3 下坐标按左上角算、只做右键单击，不改其它键":
        "Extra notes (optional): e.g. coordinates from top-left at 4:3, right-click only",
    "⚠ 涉及点屏幕位置时，请填游戏分辨率和比例（如 1280x960 + 4:3）；不填 AI 只能猜，坐标会点偏。纯键盘操作可忽略。":
        "⚠ For screen-position actions, fill in game resolution and aspect ratio (e.g. 1280x960 + 4:3); otherwise AI must guess and may click off-target. Ignore for keyboard-only macros.",
    "✓ 已记录画面参数，AI 会按这个比例换算坐标。":
        "✓ Screen parameters saved; AI will scale coordinates accordingly.",
    "全局模式不用读取窗口": "Global mode needs no window",
    "读取失败，窗口可能已经关闭": "Read failed; the window may have closed",
    "客户区 {*}": "Client area {0}",
    "思考过程 · 0 字": "Thinking · 0 chars",
    "思考过程 · {*} 字": "Thinking · {0} chars",
    "添加上下文：选择要操作的目标窗口": "Add context: choose target windows",
    "把当前屏幕截图一起发给模型": "Send current screen to the model",
    "发送（Ctrl+回车）": "Send (Ctrl+Enter)",
    "累计：提示 {*} tok · 输出 {*} tok · 缓存命中 {*} tok\n上下文按 {*} tok 估算；仅为显示，不限制生成长度":
        "Total: prompt {0} tok · output {1} tok · cached {2} tok\nContext estimated at {3} tok; display only, no generation limit",
    "新会话": "New Session",
    "在左侧列表选择历史会话；点「＋」新建会话":
        "Pick a past session on the left, or click + to start a new one",
    "当前使用的 Skill：宏生成会输出可回放的事件数组；自由模式按普通对话回答":
        "Active skill: macro mode emits replayable event arrays; free mode answers normally",
    "Skill 管理：查看提示词 / 编辑 / 另存为副本":
        "Skill manager: view prompt / edit / save a copy",
    "快捷模型；选「⚙ 配置自定义模型」打开独立配置窗口":
        "Quick model; choose ⚙ Custom Model to open settings",
    "本次生成允许哪些输出类型，可多选。没勾的类型即使 AI 写了也不会执行":
        "Allowed output types for this run (multi-select). Unchecked types are not executed",
    "正在检测…": "Detecting…",
    "未检测到，可手动填写": "Not detected; enter manually",
    "这些内容会在每次生成时自动带给模型，不需要重复描述。":
        "This is sent to the model on every run; no need to repeat it.",
    "基础信息 / 偏好（称呼、常用软件、固定要求）":
        "Basics / preferences (name, apps, fixed requirements)",
    "重要数据（每行一条，例如：常用分辨率 = 1920x1080）":
        "Key facts (one per line, e.g. Resolution = 1920x1080)",
    "当前 {*} 条重要数据 · 会话与脚本库都不受影响":
        "{0} facts stored · sessions and library unaffected",
    "sk-...  （按服务商分别保存在本机）": "sk-... (stored locally per provider)",
    "默认显示掩码；点进输入框即可查看并修改完整 Key":
        "Masked by default; click the field to view and edit the full key",
    "点「获取模型」或直接输入模型名": "Click Fetch Models or type a model name",
    "展开已缓存的模型列表": "Expand cached model list",
    "生成后可预览落点与顺序": "Preview positions and order after generation",
    "等待生成脚本…": "Waiting for script…",
    "给这个宏起个名字": "Name this macro",
    "已缓存 {*} 个模型，点右侧箭头选择": "{0} models cached; use the arrow to choose",
    "用于特殊网关：Azure、自建代理、需要额外请求头的接口。":
        "For special gateways: Azure, self-hosted proxies, custom headers.",
    "超时（秒）": "Timeout (sec)",
    "接口地址自动补 /v1（已有版本段时不用管）":
        "Auto-append /v1 to API URL (ignore if versioned)",
    "不使用系统代理（localhost 和部分国内接口建议勾选）":
        "Bypass system proxy (recommended for localhost)",
    "自定义请求头（JSON，会覆盖同名默认头）":
        "Custom headers (JSON; overrides defaults with the same name)",
    "当前接口 {*} · 共 {*} 个模型，可在「接口配置 → 获取模型」刷新":
        "Provider {0} · {1} models; refresh in API Config → Fetch Models",
    "已恢复上次会话：{*}": "Restored last session: {0}",
    "暂不可发送：{*}": "Can't send yet: {0}",
    "先写下想做的事": "Write down what you want first",
    "预设": "Presets",
    "连点打卡": "Rapid clicks",
    "双击文件": "Open a file",
    "自动填表": "Fill a form",
    "游戏连招": "Game combo",
    "右键菜单": "Context menu",
    "压枪转向": "Recoil control",
    "滚轮浏览": "Scroll a page",
    "组合键保存": "Save shortcut",
    "跨窗口复制": "Copy across windows",
    "长按拖拽": "Drag and drop",
    "长按走位": "Hold to move",
    "重复输入": "Type text",
    "脚本库里的脚本请在「脚本库」页删除；这里只管理 AI 会话":
        "Delete library scripts on the Script Library page; this only manages AI sessions",
    "已删除会话「{*}」": "Deleted session \"{0}\"",
    "已创建独立会话，原有会话和脚本都保留":
        "New session created; existing sessions and scripts kept",
    "这个会话已经不存在了": "This session no longer exists",
    "这个脚本已经不存在了": "This script no longer exists",
    "已恢复 {*} 个窗口（来自该会话）": "Restored {0} windows from this session",
    "已载入脚本库内容，可直接改脚本或在上方继续追问；原脚本不会被覆盖":
        "Library script loaded; edit it or keep chatting. The original is not overwritten",
    "脚本已修改，点「应用编辑」校验并刷新预览":
        "Script edited. Click Apply Edit to validate and refresh preview",
    "脚本内容是空的": "Script is empty",
    "脚本校验失败：{*}": "Script validation failed: {0}",
    "已应用 {*} 条动作 · 约 {*} 毫秒": "Applied {0} actions · about {1} ms",
    "脚本未通过校验：{*}": "Script failed validation: {0}",
    "还没有可变速的脚本": "No script to retime",
    "变速失败：{*}": "Retiming failed: {0}",
    "已按 {*} 调整动作节奏 · {*} 条": "Retimed by {0} · {1} actions",
    "先选一个要插入的动作": "Choose an action to insert first",
    "当前脚本还没校验通过：{*}": "Script has not passed validation: {0}",
    "已插入「{*}」· 当前 {*} 条动作": "Inserted \"{0}\" · {1} actions now",
    "已复制这条回复": "Reply copied",
    "正在生成中，先停止再重试": "Generating — stop it before retrying",
    "这条回复里没有可编辑的事件数组：{*}": "No editable event array in this reply: {0}",
    "已载入 {*} 条动作，可直接编辑": "Loaded {0} actions; ready to edit",
    "已取消保存：键位保持原样，改完脚本再存":
        "Save cancelled; keys unchanged — save after editing",
    "没有更早的键位快照，请到宏页手动改热键；危险键请从脚本里移除":
        "No earlier key snapshot; change hotkeys on the Macro page and remove risky keys",
    "这条回复无法存为脚本：{*}": "Cannot save this reply as a script: {0}",
    "已存为脚本「{*}」· {*} 条动作": "Saved as script \"{0}\" · {1} actions",
    "下面是根据动作绘制的落点轨迹": "Trajectory drawn from the actions",
    "先写下你想让电脑做什么": "Describe what you want the computer to do",
    "先在对话里确认或取消上面的目标卡片":
        "Confirm or cancel the target card in the chat first",
    "脚本草稿校验未通过，已保留草稿并继续生成新回复":
        "Draft failed validation; kept as draft and generating a new reply",
    "请先选择服务商并填写 API Key（本地服务可留空）":
        "Choose a provider and enter an API key (local services may be blank)",
    "请先获取或填写模型名": "Fetch or enter a model name first",
    "在对话里确认目标窗口，确认后开始生成":
        "Confirm the target window in the chat to start generating",
    "已取消：想法还留在输入框里": "Cancelled; your idea stays in the input box",
    "生成中…": "Generating…",
    "已保存这条消息，开始生成": "Message saved; generation started",
    "正在生成，请稍候…": "Generating, please wait…",
    "已暂停生成，点「继续」恢复或点■停止":
        "Generation paused. Click Resume or ■ to stop",
    "已继续生成…": "Generation resumed…",
    "已停止生成，这条消息仍保留在会话里":
        "Generation stopped; this message stays in the session",
    "生成失败：{*}": "Generation failed: {0}",
    "生成失败，可修改想法后重试": "Generation failed. Edit your idea and retry",
    "补充画面参数后，AI 会按正确比例重新生成坐标":
        "Add screen parameters and AI will regenerate scaled coordinates",
    "AI 需要先确认画面比例 · 直接回复分辨率和比例即可":
        "AI needs the aspect ratio first · just reply with resolution and ratio",
    "已生成 {*} 条动作 · 约 {*} 毫秒，可继续修改脚本或直接保存":
        "Generated {0} actions · about {1} ms. Edit the script or save it",
    "还没有可保存的宏": "No macro to save yet",
    "取消（保持键位）": "Cancel (keep bindings)",
    "确认并恢复上一个键位": "Confirm and restore previous bindings",
    "{*} 条动作 · {*}ms · 点击 {*} / 按键 {*} / 移动 {*} / 滚轮 {*} / 切窗 {*}":
        "{0} actions · {1}ms · clicks {2} / keys {3} / moves {4} / wheel {5} / window switches {6}",
    "已另存为新脚本：{*}（原脚本未改动）": "Saved as a new script: {0} (original unchanged)",
    "当前没有可更新的原脚本": "No original script to update",
    "更新失败：原脚本文件不可写": "Update failed: original file is read-only",
    "已更新原脚本：{*}": "Original script updated: {0}",
    "正在生成 · 已运行 {*}s · 执行过程已恢复到对话流":
        "Generating · {0}s elapsed · progress restored to the chat",
    "失败": "Failed",

    # ---- 通用对话框 ----
    "选择录制目标": "Choose Recording Target",
    "窗口模式下动作会发给该窗口，不抢焦点；也可以选「应用全局」。选中后可用「屏幕拾取」直接点游戏窗口。":
        "In window mode actions go to that window without stealing focus; you can also pick Global. Then use Screen Pick to click the game window.",
    "找不到窗口？输入窗口标题或进程名，例如 cs2":
        "Can't find it? Type a window title or process, e.g. cs2",
    "屏幕拾取": "Screen Pick",
    "用这个": "Use This",
    "输出键包含鼠标左键": "Output key includes left click",
    "已自动备份当前配置": "Current config backed up automatically",
    "若无法返回，按 ": "If you cannot get back, press ",
    " 恢复到本次备份。": " to restore this backup.",
    "确定继续": "Continue",
    "选择要操作的窗口": "Choose Target Windows",
    "AI 无法自己查看或切换窗口。请按你希望的操作顺序勾选窗口，生成时会按这个顺序组织动作（例如先 QQ、再微信）。":
        "AI cannot see or switch windows. Tick them in the order you want actions performed (e.g. QQ first, then WeChat).",
    "没有检测到可见窗口，可稍后重试。": "No visible windows detected. Try again later.",
    "键位冲突提醒": "Key Conflict Warning",
    "这段宏会输出与热键相同的按键": "This macro outputs the same keys as your hotkeys",
    "接口配置 · 自定义模型": "API Config · Custom Model",
    "生成结果 · 脚本编辑": "Result · Script Editor",
    "高级接口设置": "Advanced API Settings",
    "管理 AI 宏生成 Skill": "Manage AI Macro Skills",
    "选择要回放的脚本 · 选中后回宏页面调参数，再点「开始回放」":
        "Choose a script to play · then tune settings and click Start Playback",

    # ---- AI 配置 / 记忆对话框 ----
    "AI 记忆与偏好": "AI Memory & Preferences",
    "清空记忆": "Clear Memory",
    "保存记忆": "Save Memory",
    "清空 AI 记忆": "Clear AI Memory",
    "确定清空基础信息与重要数据吗？环境修正会一并撤销。":
        "Clear the basics and all key facts? Environment fixes will be undone too.",
    "获取模型中…": "Fetching models…",
    "测速中…": "Testing…",
    "收起修正": "Hide Details",
    "录制与回放共用": "For record & play",
    "选定目标窗口后：自动切到该窗口前台执行，窗口挪动位置也会跟随":
        "Target window: auto-activate & follow position",
    "「应用全局」在当前屏幕执行；回放中按 Esc 可随时急停":
        '"Global" plays on screen; Esc stops anytime',
    "后台投递（实验）": "Background Post (beta)",
    "不抢鼠标直接发消息；QQ/浏览器多不支持，默认关闭":
        "Post messages without focus; unsupported by many apps",
    "后台投递 · 实验模式": "Background Post (beta)",
    "已绑定目标窗口": "Target window bound",
    "后台执行 · 不抢鼠标": "Background · no focus steal",
    "前台执行 · 目标窗口": "Foreground · target window",
    "选定窗口后，回放会自动切到该窗口前台执行并跟随窗口位置；也可选「应用全局」在当前屏幕执行。可用「屏幕拾取」直接点窗口。":
        "Replay auto-activates the chosen window and follows its position; or choose Global to play on screen. Use Screen Pick to point at a window.",
    "请求地址：": "Endpoint: ",
    "还原度自检：": "Fidelity check: ",
    "下面是根据生成动作绘制的落点轨迹":
        "Landing path drawn from the generated actions",
    "已读取当前画面 · 下面是根据生成动作绘制的落点轨迹":
        "Screen captured · landing path drawn from the generated actions",
    "已暂停 · 点 ▶ 继续": "Paused · click ▶ to resume",
    "已打开独立配置窗口：在「模型」里输入自定义名，或点「获取模型」":
        "Config window opened — type a custom name under Model, or click Fetch Models",
    "未选模型 · 点「接口配置 → 获取模型」":
        "No model selected · API Config → Fetch Models",
    "点「获取模型」或直接输入模型名":
        "Click Fetch Models or type a model name",
    "高级参数": "Advanced",
    "测试延迟": "Test Latency",
    "获取模型": "Fetch Models",

    # ---- 录制目标 / 浮条 ----
    "应用全局": "Global",
    "不绑定窗口，等价真实鼠标键盘操作（会移动指针）":
        "Not bound to a window — behaves like real mouse/keyboard (moves the pointer)",
    "桌面": "Desktop",
    "待开始": "Waiting",
    "回放中": "Playing",
    "已暂停": "Paused",
    "正在回放 · 点这里停止": "Playing · click here to stop",
    "已架好 · 等录制键": "Armed · waiting for the record key",
    "已暂停 · 点「继续」从断点接着放": "Paused · click Resume to continue from the breakpoint",
    "运行中": "Running",
    "连点中…": "Clicking…",
    "已取消": "Cancelled",
    "未抓到事件": "No events captured",
    "后台执行 · 不影响前台": "Runs in background · no focus stealing",
    "全局输入": "Global input",
    "选择模式 · 点「选择」带回宏页面": "Pick mode · click Select to return to Macro",
    "Skill 名称": "Skill name",
    "全局 · 按屏幕物理像素（分辨率一致时选这个）":
        "Global · screen pixels (use this when resolutions match)",
    "准备抓取…": "Getting ready…",
    "点击屏幕上任意位置取点 · Esc 取消": "Click anywhere on screen to pick a point · Esc to cancel",
    "支持鼠标左/右/中键与侧键 1、2 · Esc 取消":
        "Left/right/middle mouse and side buttons 1, 2 · Esc to cancel",
    "保存为坐标预设": "Save as Coordinate Preset",
    "保存": "Save",
    "绑定键位": "Bind Key",
    "按下一个键或鼠标键": "Press any key or mouse button",
    "绑定脚本热键": "Bind Script Hotkey",
    "按下这个键就直接回放这条脚本": "Press this key to play the script directly",
    "未选择脚本": "No script selected",
    " 事件": " events",

    # ---- 关闭到托盘 ----
    "点右上角 ✕ 或最小化都收进托盘，用托盘菜单「退出」才真正关闭":
        "✕ or minimize hides to the tray; use Quit in the tray menu to really exit",

    # ---- 设置 / 壁纸 / 电源 ----
    "打开系统调色盘选任意主色": "Open the system color picker",
    "把最近一份备份写回来，并重载界面": "Restore the latest backup and reload the UI",
    "打开后可以把任意键绑到多个功能上；Esc 仍保留给全局急停":
        "When on, any key can drive multiple features; Esc stays as emergency stop",
    "{*} · {*} · 出问题按 Alt + 回车 恢复":
        "{0} · {1} · press Alt+Enter to recover",
    "统一触发开始键": "Unified Trigger Start Key",
    "脚本热键": "Script Hotkey",
    "连点器触发键": "Clicker Trigger Key",
    "总开关：关闭后录制 / 回放 / 连点 / 统一触发的开始键全部失效，停止键仍然可用":
        "Master switch: when off, start keys for record / playback / clicker / unified trigger stop working; stop keys still work",
    "点击打开原项目仓库": "Open the original repository",
    "没启动起来，看看对应页面的提示": "Failed to start; check the hint on that page",
    "总开关已关闭 · 所有开始键暂停，停止键仍可用":
        "Master switch off · all start keys paused, stop keys still work",
    "总开关已开启 · 开始键恢复": "Master switch on · start keys restored",
    "总开关键": "Power Hotkey",
    "绑定总开关键": "Bind the power hotkey",
    "按一下切换总开关；关掉时也能用它打开":
        "Press to toggle the master switch; works even while switched off",
    "一键切换总开关，关着也能按开":
        "Toggle the master switch in one key; turns it back on while off",
    "关掉总开关后，录制 / 回放 / 连点 / 统一触发的开始键都失效；"
    "这一把键随时能把开关打开":
        "When the master switch is off, record / playback / clicker / unified "
        "start keys stop working; this key always turns it back on",
    "当前键与「{*}」相同，可以改绑；Esc 仍留给全局急停":
        "This key is also used by {0}; you may still rebind it, "
        "while Esc stays reserved for emergency stop",
    "Alt+Enter 已收到，但当前没有运行中的任务":
        "Alt+Enter received, but nothing is running",
    "Alt+Enter 应急恢复：正在停止任务并还原备份":
        "Alt+Enter emergency restore: stopping tasks and restoring backup",
    "没有可恢复的备份": "No backup to restore",
    "本机品牌图片（assets/brand/logo.jpg）": "Local brand image (assets/brand/logo.jpg)",
    "保存为坐标预设": "Save as Coordinate Preset",
    "已选点  ({*}, {*})": "Picked ({0}, {1})",
    "{*} 触发 · 输出 {*} · {*}": "{0} triggers · output {1} · {2}",

    # ---- 系统对话框：标题与文件过滤器 ----
    "导出录制": "Export Recordings",
    "导出选中录制": "Export Selected Recordings",
    "导入录制": "Import Recordings",
    "导出壁纸预设": "Export Wallpaper Preset",
    "导入壁纸预设": "Import Wallpaper Preset",
    "选择壁纸文件夹": "Select Wallpaper Folder",
    "选择 Wallpaper Engine 项目 / 工坊目录":
        "Select a Wallpaper Engine project / workshop folder",
    "选择壁纸（图片 / GIF / 视频）": "Select wallpapers (image / GIF / video)",
    "JSON 文件 (*.json)": "JSON files (*.json)",
    "JSON (*.json)": "JSON (*.json)",
    "壁纸 (*.jpg *.jpeg *.png *.webp *.bmp *.gif *.mp4 *.webm *.avi *.mkv *.mov)":
        "Wallpapers (*.jpg *.jpeg *.png *.webp *.bmp *.gif *.mp4 *.webm *.avi *.mkv *.mov)",

    # ---- 补充：tooltip / 说明 ----
    "新建独立会话（不删旧会话与脚本）":
        "Start a new session (keeps old sessions and scripts)",
    "载入选中的会话或脚本": "Load the selected session or script",
    "只删除 AI 会话，不动脚本库": "Deletes the AI session only; library untouched",
    "鼠标移动的采样间隔，越小轨迹越细":
        "Mouse sampling interval; smaller means finer paths",
    "按住超过这个时长的键，回放时压成一次短按":
        "Holds longer than this are compressed into one tap on playback",
    "开始录制时会先让你挑一个窗口，也能选「应用全局」":
        "You will pick a window when recording starts; Global is also available",
    "等价真实鼠标键盘，会移动指针、抢焦点":
        "Real mouse/keyboard input; moves the cursor and takes focus",
    "目标窗口没找到，本次改用全局模式":
        "Target window not found; using global mode this time",
    "目标窗口处于最小化，后台投递可能无效":
        "Target window is minimized; background input may not work",
    "功能与设置结构移植自 ": "Ported from ",
    " · 本机 Python / PySide6 实现": " · local Python / PySide6 implementation",
    "Alt + 回车": "Alt + Enter",
    "再按一下全部停止": "press again to stop all",
    "松开即停，再按从头": "release to stop, press to restart",
    "松开暂停，再按接着": "release to pause, press to resume",

    # ---- 连点器 / 宏页：绑定说明 ----
    "点「绑定」后按任意键或鼠标侧键，侧键同样能绑":
        "Click Bind, then press any key or a mouse side button",
    "Esc 是全局急停，任何时候都能立刻停下":
        "Esc is the global emergency stop, always available",
    "后台模式把动作发给目标窗口，不动你的鼠标":
        "Background mode sends actions to the target window without moving your cursor",
    "全局模式等价真人操作，回放时别碰键盘鼠标":
        "Global mode acts like a real user; hands off during playback",

    # ---- 脚本库：统计与日期 ----
    "共 {*} 条 · 本地保存": "{0} total · stored locally",
    "今天 {*}": "Today {0}",
    "昨天 {*}": "Yesterday {0}",

    # ---- 壁纸页：tooltip ----
    "从本机选择图片 / GIF / 视频": "Choose images / GIF / video from this PC",
    "扫描文件夹并批量加入": "Scan a folder and add in bulk",
    "把选中的壁纸应用到底层": "Apply the selected wallpaper",
    "从列表隐藏，原文件不动": "Hide from list; file untouched",
    "恢复一个被隐藏的壁纸": "Restore a hidden wallpaper",
    "从库中移除，原文件不动": "Remove from library; file untouched",
    "自动找 Steam 创意工坊与 WE 项目": "Auto-find Steam Workshop and WE projects",
    "手动指定项目 / 工坊 / Steam 目录": "Pick project / workshop / Steam folder manually",
    "把选中的本机壁纸加入下方壁纸库": "Add the selected local wallpaper to the library",
    "Pause / 继续播放": "Pause / resume playback",
    "暂停 / 继续播放": "Pause / resume playback",
    "继续播放": "Resume playback",
    "关闭壁纸并清空当前选择": "Turn off wallpaper and clear the selection",
    "把当前设置存成 JSON": "Save current settings as JSON",
    "从 JSON 恢复设置": "Restore settings from JSON",
    "跟随主题默认色": "Follow theme color",
    "信号青柠": "Signal Lime",
    "仪表青": "Instrument Cyan",
    "铜橙": "Copper",
    "琥珀黄": "Amber Yellow",
    "停止连点": "Stop Clicking",
    "取消待命": "Cancel Arming",
    "停止并保存": "Stop & Save",
    "结束回放": "End Playback",
    "只标记状态与主操作，其余保持中性色": "Marks state and primary action only; everything else stays neutral",
    "正在加载界面组件": "Loading interface components",
    "本机输入引擎就绪": "Local input engine ready",
    "本地宏控制台": "LOCAL MACRO CONSOLE",
    "雾紫": "Mist Purple",
    "钢蓝": "Steel Blue",
    "松绿": "Pine Green",
    "樱粉": "Sakura Pink",
    "暖橙": "Warm Orange",
    "绛红": "Crimson",

    # ---- AI 页：环境 / 记忆 / 会话 ----
    "请求地址：{*}": "API URL: {0}",
    "就绪": "Ready",
    "配置": "Config",
    "自定义": "Custom",
    "OpenAI 兼容": "OpenAI compatible",
    "重要数据 {*} 条；已修正 {*} 项。检测值与修正值都会在生成时自动复用。":
        "{0} facts; {1} corrected. Detected and corrected values are reused on every run.",
    "搜索会话与脚本": "Search sessions and scripts",
    "打开生成结果": "Open generated result",
    "查看并修正本机环境信息": "View and fix local environment",
    "查看与编辑记忆中的偏好": "View and edit memory preferences",
    "已注入上下文 · {*}": "Context injected · {0}",
    "复制这条回复": "Copy this reply",
    "用同样的想法重新生成": "Regenerate with the same idea",
    "把这次生成的动作存进脚本库": "Save these actions to the script library",
    "把这条回复放进右侧脚本编辑器继续改":
        "Open this reply in the script editor",
    "技能": "Skill",
    "屏幕画面": "Screen",
    "已附上": "attached",
    "宏生成": "Macro generation",
    "暂停生成": "Pause generation",
    "继续生成": "Resume generation",
    "游戏": "Game",
    "内置 · {*}": "Built-in · {0}",

    # ---- 环境摘要 / 上下文详情 ----
    "屏幕 {*}": "Screen {0}",
    "游戏 {*}": "Game {0}",
    "记忆 {*} 条": "{0} memories",
    "屏幕截图": "Screenshot",
    "未附上": "not attached",
    "模型 · {*}": "Model · {0}",
    "技能 · {*}": "Skill · {0}",
    "屏幕画面 · {*}": "Screen · {0}",
    "游戏分辨率 · {*}": "Game resolution · {0}",
    "当前窗口 · {*}": "Foreground · {0}",
    "已检测窗口 {*}": "Detected window: {0}",
    "记忆 · {*} 条重要数据": "Memory · {0} facts",
    "就绪 · {*} · {*} · {*}": "Ready · {0} · {1} · {2}",
    "系统未知": "System unknown",
    "分辨率未知": "Resolution unknown",
    "DPI 未知": "DPI unknown",
    "鼠标速度未知": "Mouse speed unknown",
    "当前窗口未知": "Foreground unknown",
    "还没有保存重要数据": "No key facts saved",
    "已保存基础信息": "Basics saved",
    "已修正 {*} 项": "{0} corrected",
    "重要数据 {*} 条": "{0} facts",
    "配置 {*}": "Config {0}",
    "Provider 自定义": "Provider Custom",
    "任意 /chat/completions 网关": "Any /chat/completions gateway",
    "收起电脑环境字段": "Collapse environment fields",
    "查看并修正检测不准确的环境信息": "View and fix inaccurate environment info",
    # 壁纸库计数是 f"共 {n} 张可用" 拼的，必须走模板才翻得到
    "共 {*} 张可用": "{0} available",
    "共 {*} 张可用 · {*} 张已隐藏": "{0} available · {1} hidden",
    # 空状态 / 未配置提示（没有数据时才会出现，之前一直漏翻）
    "还没有录制": "No recordings yet",
    "没有匹配的脚本": "No matching scripts",
    "未命名": "Untitled",
    "换个关键词，或者清空搜索框": "Try another keyword, or clear the search box",
    "在宏录制页点「开始录制」，选个窗口后按录制键开录，再按一次就保存":
        "Open Macro Recorder, click Start Recording, pick a window, "
        "press the record key, then press it again to save",
    "尚未填写 API Key（本地服务可留空）":
        "No API key yet (optional for local services)",
    "请先填写接口地址": "Set the API endpoint first",
    # ---- v2 新外壳 / 壁纸引擎 / AI 空态 ----
    "急停": "Stop", "最近记录": "Recent", "条": "items",
    "未绑定": "Unbound", "总开关快捷键": "Power hotkey",
    "本机运行 · 数据不上传": "Local only · nothing leaves this machine",
    "正在整理你的工作台": "Setting up your workspace",
    "全部脚本": "All scripts",
    "只用于状态、数据与焦点，其余保持墨色":
        "Only for state, data and focus; everything else stays ink",
    "对话": "Chat", "游戏压枪": "Recoil control", "回车确认": "Press Enter",
    "在屏幕中央的按钮上每 100 毫秒点击一次，共 20 次":
        "Click the button in the middle of the screen every 100 ms, 20 times",
    "按住鼠标左键，同时向下小幅移动鼠标做压枪宏":
        "Hold left click while nudging the mouse down to control recoil",
    "等待 1 秒后按回车键": "Wait 1 second, then press Enter",
    "切换历史会话或脚本": "Switch between sessions and scripts",
    "扫描本机": "Scan local", "指定目录": "Choose folder",
    "加入壁纸库": "Add to library", "添加文件": "Add files",
    "添加文件夹": "Add folder", "设为当前": "Set current",
    "隐藏": "Hide", "恢复隐藏": "Restore hidden", "清除当前": "Clear current",
    "导出预设": "Export preset", "导入预设": "Import preset", "效果": "Effects",
    "功能与设置结构移植自": "Settings layout adapted from",

    # ---- 急停改绑 / 动态冲突提示 / 总开关提示 / 预览展开收起模板 ----
    "当前急停键 {*}：在任意软件前台按下立即全停；录制宏时自动跳过这一键":
        "Current emergency stop: {0} · press anywhere to stop everything; never recorded in macros",
    "当前键与「{*}」相同，可以改绑":
        "This key is also used by {0}; you can still rebind it",
    "已停止：{*}": "Stopped: {0}",
    "{*} 固定用于全局急停，不能被其它功能占用，换一个键":
        "Emergency stop ({0}) is reserved for global stop and cannot be assigned elsewhere; pick another key",
    "{*} 已经是「{*}」，两个功能会同时触发；换一个键":
        "{0} is already used by {1}; both would trigger together. Choose another key",
    "{*} 是全局急停，不能当开始键":
        "{0} is the global emergency stop key and cannot be a start key",
    "总开关已关闭 · 按 {*} 或点右上角「总开关」再开始":
        "Power is off · press {0} or click Power (top right) to start",
    "…… 还有 {*} 条 · 点击展开": "… {0} more · Click to expand",
    "「应用全局」在当前屏幕执行；回放中按 {*} 可随时急停":
        "Global target runs on the current screen; press {0} anytime to emergency stop",
    "{*} 是全局急停，任何时候都能立刻停下":
        "{0} is global emergency stop and can stop tasks at any time",
    "触发键与输出键相同，运行期间触发键已临时屏蔽；按 {*} 或「停止」结束":
        "Trigger and output keys are identical; trigger is temporarily disabled while running. Press {0} or Stop to end",
    "{*} 用了急停键 {*}，它会和全局急停同时触发":
        "{0} uses emergency stop key {1}; both would trigger at once",
    "{*} 与 {*} 都是 {*}，会互相触发":
        "{0} and {1} both use {2} and may trigger each other",
    "脚本「{*}」热键": "Hotkey of script \"{0}\"",
}



# 多点位连点（先后顺序 / 同时点）词条
TEXT.update({
    "多点位": "Multi-point",
    "多点位坐标": "Multi-point Coords",
    "先后顺序": "Sequential",
    "同时点": "Simultaneous",
    "点位方式": "Multi-point Mode",
    "按先后顺序或同时点": "Sequence or simultaneous",
    "按顺序轮流点击多个点位，或每个节拍同时点全部点位": "Click points in order, or all points on each beat",
    "先后顺序：每拍按 1→2→… 轮流点一个位置，可用 ↑↓ 调整顺序": "Sequential: tap 1→2→… in turn; use ↑↓ to reorder",
    "同时点：每个节拍把全部点位一次点出；顺序不影响点击": "Simultaneous: fire all points together each beat; order does not matter",
    "还没有点位，点下方「＋ 屏幕取点」在屏幕上点选": "No points yet — click + Screen Pick below to choose on screen",
    "屏幕上显示点位圆圈与序号": "Show numbered point circles on screen",
    "顺序模式接着上次位置点": "Resume sequential order from last point",
    "当前为多点位模式（左侧多点位坐标生效）": "Multi-point mode active (see Multi-point Coords on the left)",
    "多点位还没有坐标，先点「＋ 屏幕取点」添加点位": "No points yet — click + Screen Pick to add points first",
    "请先停止连点再编辑多点位": "Stop clicking before editing points",
    "在屏幕上连续点选多个位置，圆圈带序号，确认后保存": "Click multiple positions on screen; numbered circles are saved after Confirm",
    "点空白加圈 · 拖圆微调 · 点圆调序": "Click empty space to add · drag circles to fine-tune · click circle to reorder",
    "先后 1→2": "Seq 1→2",
    "确认": "Confirm",
    "前移": "Move Up",
    "后移": "Move Down",
    "撤销": "Undo",
    "点": "Point",
    "个点位": "points",
    "顺序": "seq",
    "同时": "parallel",
    "循环次数": "Cycle Count",
    "0 = 无限循环；1 = 所有点完整走一遍": "0 = infinite; 1 = one full pass over all points",
    "多点位专用循环次数：0 为无限循环；先后顺序下 1 轮 = 所有点按顺序各点一次": "Multi-point cycle count: 0 = infinite; in Sequential, 1 cycle taps every point once in order",
    "先后顺序：每拍点 1 个位置，按 1→2→… 循环；循环次数 1 = 所有点各点一次，0 = 无限（可用 ↑↓ 调序）": "Sequential: taps 1→2→… each beat. Cycles 1 = every point tapped once, 0 = infinite (↑↓ to reorder)",
    "同时点：每拍一次点完全部点位；循环次数 1 = 点一轮，0 = 无限": "Simultaneous: taps all points each beat. Cycles 1 = one round, 0 = infinite",
    "多点位模式请用下方「循环次数」（0 = 无限）": "In Multi-point mode, use Cycle Count below (0 = infinite)",
    "多点位请用「循环次数」（0 = 无限）": "Use Cycle Count for Multi-point (0 = infinite)",
})

# 并联支路开关 + 界面动效词条
TEXT.update({
    "连点支路": "Clicker Branch",
    "宏支路": "Macro Branch",
    "脚本支路": "Scripts Branch",
    "统一触发": "Unified Trigger",
    "统一触发支路": "Unified Branch",
    "总闸断": "Master OFF",
    "总开关已关": "Power OFF",
    "支路已关闭": "Branch OFF",
    "总开关：关闭后录制 / 回放 / 连点 / 统一触发的开始键全部失效，停止键仍然可用":
        "Master Power: when off, all record / play / clicker / unified start keys are disabled; Stop keys still work",
    "连点支路：关闭后即使总开关开着，连点热键与开始也不会触发":
        "Clicker branch: when off, clicker hotkey and Start stay idle even if Master Power is on",
    "宏支路：关闭后录制键、回放键与宏页开始不响应，防止键位误触":
        "Macro branch: when off, record/play hotkeys and Macro page buttons ignore start to prevent accidental triggers",
    "脚本支路（并联于总开关）": "Scripts Branch (parallel to Master Power)",
    "控制脚本库回放与每条脚本的独立热键；关闭后热键不误触":
        "Controls Script Library playback and per-script hotkeys; hotkeys are ignored when off",
    "脚本支路：关闭后脚本库回放与脚本独立热键暂停，录制/回放主热键不受影响":
        "Scripts branch: Script Library playback and per-script hotkeys pause when off; main record/play keys still work",
    "支路开关（并联）": "Branch Switches (Parallel)",
    "总开关管全部，支路各管一路": "Master Power controls all; each branch controls one circuit",
    "连点触发键与连点页开始连点": "Clicker trigger key and Clicker page Start",
    "录制键、回放键与宏页录制/回放": "Record / Play keys and Macro page Record / Play",
    "脚本库回放与每条脚本的独立热键": "Script Library playback and per-script hotkeys",
    "统一触发开始键（同步下方启用统一触发）":
        "Unified trigger key (syncs with Enable Unified Trigger below)",
    "关闭后该支路立即停下，热键不再触发；总开关与停止键不受影响":
        "Turning off stops this branch immediately and ignores its hotkeys; Master Power and Stop keys are unaffected",
    "总开关当前已开启：只有对应支路也打开，该功能的热键和开始按钮才会执行。":
        "Master Power is ON: a feature runs only when both Master Power and its own branch switch are on.",
    "总开关当前已关闭：所有支路都不会启动；打开总开关后按各支路开关决定谁能运行。":
        "Master Power is OFF: no branch can start. Turn Master Power on to let individual branch switches decide.",
    "界面动效": "UI Animations",
    "弹窗弹出与收回动画、右下角提示滑入滑出、切页淡入与开关过渡":
        "Dialog open/close motion, corner notice slide/fade, page fade-in and switch transitions",
    "支路已关闭，统一触发已跳过：": "Branch off, skipped by Unified Trigger: ",
})
PHRASES.update({
    "第 {*} 点": "Point {0}",
})
def _compile_phrases() -> list:
    """把 PHRASES 编成正则：{*} 变成捕获组，按出现顺序回填到英文 {0}{1}。"""
    import re as _re
    out = []
    for zh, en in PHRASES.items():
        parts = zh.split("{*}")
        inner = "(.+?)".join(_re.escape(p) for p in parts)
        try:
            rx = _re.compile("^" + inner + "$", _re.S)
            # 非锚定版：整句里夹着「配置 19:40」「已保存 xxx」时也能替换
            rxs = _re.compile(inner, _re.S)
        except _re.error:
            continue
        out.append((len(zh), zh, en, rx, rxs))
    out.sort(key=lambda item: -item[0])
    return out


_PHRASE_RX = _compile_phrases()

# 不带占位符的短词条（自定义 / 就绪 / 配置）：按空白切开后单独查
_PLAIN_MAP = {zh: en for zh, en in PHRASES.items() if "{*}" not in zh}

# 不含占位符的整句：可以安全地做子串替换。
# 「Esc 是全局急停…」这种带空格的句子会被分段逻辑切成两半，
# 只有先按整句替换才不会漏。
_PLAIN_PHRASES = sorted(
    # 含空格的中文词条会被分段逻辑按空白切开（Provider 自定义 / 暂停 / 继续播放），
    # 整句又匹配不上，只能先用子串替换。只取带空格的，避免短词误伤长句。
    [(zh, en) for zh, en in list(PHRASES.items()) + list(TEXT.items())
     if "{*}" not in zh and len(zh) >= 4 and (" " in zh or "／" in zh)],
    key=lambda kv: -len(kv[0]),
)


def _fill_phrase(en: str, groups: tuple, depth: int = 0) -> str:
    """把英文模板里的 {0} {1} 换回捕获到的值，避免 format 碰到花括号。

    填进去的值本身也可能是中文短语（接口名「自定义」、状态「就绪」），
    先查一次词典；查不到就原样保留（模型名、窗口名等数据不翻）。
    """
    import re as _re

    def sub(m):
        try:
            val = str(groups[int(m.group(1))])
        except (IndexError, ValueError):
            return m.group(0)
        # 填入的值本身可能是「配置 19:40」「自定义」，再走一遍翻译
        return _translate(val, depth + 1)

    return _re.sub(r"\{(\d+)\}", sub, en)


def _match_phrase(text: str, depth: int = 0) -> str | None:
    for _n, _zh, en, rx, _rxs in _PHRASE_RX:
        m = rx.match(text)
        if m:
            return _fill_phrase(en, m.groups(), depth)
    return None


# 语言值在进程内缓存：i18n.t() 每翻一条未命中的文案都要问一次
# is_en()，而 config.get() 每次都要 stat 一次配置文件再把整个字典
# 拷一份（实测 67us）。一次切页 691 次翻译就是 40ms 白扔在磁盘调用上。
# 语言只会被 set_language() 改，改完同步刷新缓存即可。
_LANG: str | None = None


def language() -> str:
    global _LANG
    if _LANG is None:
        # 关键：用 None 当默认值区分「用户从没选过」和「用户选了中文」。
        # 只有从没选过时，才让安装向导的语言决定界面语言。
        saved = config.get("language", None)
        if saved is None:
            saved = _installer_language() or ZH
        _LANG = EN if str(saved) == EN else ZH
    return _LANG


def reload_language() -> None:
    """外部（配置文件被手改）时强制重读。"""
    global _LANG
    _LANG = None
    t.cache_clear()


def set_language(lang: str) -> None:
    global _LANG
    _LANG = "en" if lang == "en" else "zh"
    config.put("language", _LANG)
    t.cache_clear()


def is_en() -> bool:
    return language() == EN


# 未整句命中时用的词组兜底：长句/富文本里也把这些常见词换掉，
# 避免英文模式下一大片中文残留。
_SUBST = sorted(
    [(k, v) for k, v in TEXT.items() if len(k) >= 2 and
     not any(c in k for c in '<>&\n')],
    key=lambda kv: -len(kv[0]),
)


@lru_cache(maxsize=4096)
def t(text: str) -> str:
    """翻译一段界面文案；英文模式下整句优先、模板次之、词组兜底。

    结果做进程内缓存：状态行/流式步骤会反复传同一句，
    每次跑两百多条模板正则会把生成过程拖慢。
    """
    return _translate(text, 0)


def _translate(text: str, depth: int = 0) -> str:
    """t() 的实际实现；depth 限制模板套模板的递归（配置 19:40 → 值再翻）。"""
    if not is_en() or not text:
        return text
    if depth > 3:
        return text
    # 富文本里的 &nbsp; 会挡住整句匹配（「&nbsp;&nbsp;点『绑定』…」），
    # 先归一成普通空格再查；显示上几乎无差别。
    if "&nbsp;" in text:
        return _translate(text.replace("&nbsp;", " "), depth + 1)
    exact = TEXT.get(text)
    if exact is not None:
        return exact
    # 没有中文就不用处理，省掉每帧的字符串扫描
    if not any('\u4e00' <= ch <= '\u9fff' for ch in text):
        return text
    # 动态句子：按结构匹配，能处理「已保存：xxx」「已选 3 条」这类拼接文案
    hit = _match_phrase(text, depth)
    if hit is not None:
        return hit
    # 富文本：按标签切开，逐段翻译可见文本（含开头/结尾的裸文本），
    # 标签属性里的颜色值不动。旧实现只处理「>…<」中间段，末尾那段
    # 永远漏翻，就是「· 点『绑定』后按任意键…」一直中文的原因。
    if '<' in text and '>' in text:
        import re as _re
        chunks = _re.split(r'(<[^>]*>)', text)
        return ''.join(
            chunk if chunk.startswith('<') else _translate(chunk, depth + 1)
            for chunk in chunks
        )
    out = text
    # 带图标前缀 / 后缀数字的变体：把最长匹配词整段换掉。
    # 只在整句就是词典键、或词典键两边只剩符号/数字/空格时才做，
    # 避免「按壁纸库设置」被拆成半中半英的怪串。
    for zh, en in _SUBST:
        if len(zh) >= 3 and zh == out:
            return en
    # 富文本已在前面处理；普通串里把夹在标点间的独立词条换掉
    import re as _re
    plain = out
    for zh, en in _PLAIN_PHRASES:
        if zh in plain:
            plain = plain.replace(zh, en)
    if plain != out:
        out = plain          # 先换掉能换的，剩下的继续按模板/分段处理
    # 单段纯词条（「屏幕截图」「自定义」）不走分段逻辑，这里补一次
    word = _PLAIN_MAP.get(out)
    if word is not None:
        return word
    # 模板出现在句子中间时（「就绪 · 配置 19:40 · 自定义」），
    # 分段会把「配置」和「19:40」切开，模板永远匹配不上整段。
    # 先在整句里找一次模板，替换掉再走分段。
    subbed = out
    for _round in range(3):        # 一句里可能有两三个带占位符的片段
        before = subbed
        for _n, zh, en, _rx, rxs in _PHRASE_RX:
            if "{*}" not in zh:
                continue
            m = rxs.search(subbed)
            if m:
                subbed = (subbed[:m.start()]
                          + _fill_phrase(en, m.groups(), depth)
                          + subbed[m.end():])
        if subbed == before:
            break
    if subbed != out:
        out = subbed
    # 顿号也要当分隔符：上下文摘要「屏幕 X、游戏 Y、记忆 N 条」整段
    # 按空白切不开，一直是中文残留。
    parts = _re.split(r'([·:：、\s]+)', out)
    if len(parts) > 1:
        changed = False
        for i, seg in enumerate(parts):
            if len(seg) < 2:
                continue
            if seg in TEXT:
                parts[i] = TEXT[seg]
                changed = True
                continue
            # 分段本身也可能是一条模板（「点『绑定』后…」没有占位符），
            # 或者带占位符的短句（「配置 19:40」）。整句匹配走不通时再试一次。
            plain_word = _PLAIN_MAP.get(seg)
            if plain_word is not None:
                parts[i] = plain_word
                changed = True
                continue
            hit = _match_phrase(seg, depth)
            if hit is not None:
                parts[i] = hit
                changed = True
        if changed:
            return ''.join(parts)
    return out
