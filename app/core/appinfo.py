# -*- coding: utf-8 -*-
"""前台窗口识别：拿到当前应用名，用于录制文件命名和顶部提示。

只用 Win32 公开接口（ctypes 调用 user32 / kernel32），
非 Windows 平台退化成标题解析，不影响程序运行。
"""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

# exe 名 -> 友好名，命中就用后者
FRIENDLY = {
    "RobloxPlayerBeta": "Roblox",
    "RobloxStudioBeta": "Roblox Studio",
    "chrome": "Chrome",
    "msedge": "Edge",
    "firefox": "Firefox",
    "Code": "VS Code",
    "devenv": "Visual Studio",
    "WINWORD": "Word",
    "EXCEL": "Excel",
    "POWERPNT": "PowerPoint",
    "notepad": "记事本",
    "mspaint": "画图",
    "explorer": "文件资源管理器",
    "WeChat": "微信",
    "QQ": "QQ",
    "Discord": "Discord",
    "steam": "Steam",
    "javaw": "Minecraft",
    "python": "Python",
}

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _load_libs():
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND, ctypes.POINTER(wintypes.DWORD)
    ]
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetClientRect.restype = wintypes.BOOL
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user32.ClientToScreen.restype = wintypes.BOOL
    # 64 位下 HWND 是指针，不声明 argtypes 会被 ctypes 截成 32 位，
    # 句柄一截断就会把焦点送给错误的窗口（甚至桌面）。
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]
    user32.AttachThreadInput.argtypes = [
        wintypes.DWORD, wintypes.DWORD, wintypes.BOOL,
    ]
    user32.AttachThreadInput.restype = wintypes.BOOL
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    return user32, kernel32


def _focus_hwnd(user32, kernel32, hwnd: int) -> bool:
    """把窗口切到前台，全程不注入任何按键。

    旧实现用 keybd_event(Alt) 骗过 Windows 的前台锁定，但游戏会把它当成真的
    Alt —— CS2 里按 Alt 就是 noclip，于是"切一下窗口"直接把玩家送进穿墙模式。
    这里改成临时 AttachThreadInput：让本线程共享前台线程的输入队列，
    SetForegroundWindow 就不再被锁定，整个过程不产生一个按键事件。
    """
    hwnd = int(hwnd)
    if not hwnd:
        return False
    handle = wintypes.HWND(hwnd)
    try:
        if not user32.IsWindow(handle):
            return False
        if user32.IsIconic(handle):
            user32.ShowWindow(handle, 9)       # SW_RESTORE
        fg = user32.GetForegroundWindow()
        fg_tid = 0
        if fg:
            pid = wintypes.DWORD()
            fg_tid = int(user32.GetWindowThreadProcessId(fg, ctypes.byref(pid)) or 0)
        cur_tid = int(kernel32.GetCurrentThreadId())
        attached = False
        if fg_tid and fg_tid != cur_tid:
            try:
                attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
            except Exception:
                attached = False
        try:
            # 先短暂置顶再还原，帮窗口真正拿到前台；不碰它的尺寸和位置。
            try:
                user32.SetWindowPos(handle, wintypes.HWND(-1), 0, 0, 0, 0, 0x0043)
                user32.SetWindowPos(handle, wintypes.HWND(0), 0, 0, 0, 0, 0x0003)
            except Exception:
                pass
            user32.SetForegroundWindow(handle)
            user32.BringWindowToTop(handle)
        finally:
            if attached:
                try:
                    user32.AttachThreadInput(cur_tid, fg_tid, False)
                except Exception:
                    pass
        return int(user32.GetForegroundWindow()) == hwnd
    except Exception:
        return False


def foreground_handle() -> int:
    if os.name != "nt":
        return 0
    try:
        user32, _ = _load_libs()
        return int(user32.GetForegroundWindow())
    except Exception:
        return 0


def foreground_geometry() -> tuple[int, int, int, int]:
    """前台窗口客户区在屏幕上的 (left, top, width, height)。

    游戏窗口化时，客户区就是游戏画面本身；全屏独占时通常覆盖整块屏幕。
    失败或非 Windows 返回全 0，调用方按"未检测到"处理。
    """
    if os.name != "nt":
        return (0, 0, 0, 0)
    try:
        user32, _ = _load_libs()
        hwnd = foreground_handle()
        if not hwnd:
            return (0, 0, 0, 0)
        rect = wintypes.RECT()
        if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
            return (0, 0, 0, 0)
        pt = wintypes.POINT(0, 0)
        if not user32.ClientToScreen(hwnd, ctypes.byref(pt)):
            return (0, 0, 0, 0)
        w = int(rect.right) - int(rect.left)
        h = int(rect.bottom) - int(rect.top)
        if w <= 0 or h <= 0:
            return (0, 0, 0, 0)
        return (int(pt.x), int(pt.y), w, h)
    except Exception:
        return (0, 0, 0, 0)


def window_geometry(hwnd: int) -> tuple[int, int, int, int]:
    """指定窗口客户区在屏幕上的 (left, top, width, height)。

    和 foreground_geometry 同一套算法，但按句柄读取，用于发送前确认框里
    读取用户选中的那个窗口（此时它不一定是前台窗口）。
    """
    if os.name != "nt" or not hwnd:
        return (0, 0, 0, 0)
    try:
        user32, _ = _load_libs()
        handle = wintypes.HWND(int(hwnd))
        if not user32.IsWindow(handle):
            return (0, 0, 0, 0)
        rect = wintypes.RECT()
        if not user32.GetClientRect(handle, ctypes.byref(rect)):
            return (0, 0, 0, 0)
        pt = wintypes.POINT(0, 0)
        if not user32.ClientToScreen(handle, ctypes.byref(pt)):
            return (0, 0, 0, 0)
        w = int(rect.right) - int(rect.left)
        h = int(rect.bottom) - int(rect.top)
        if w <= 0 or h <= 0:
            return (0, 0, 0, 0)
        return (int(pt.x), int(pt.y), w, h)
    except Exception:
        return (0, 0, 0, 0)


def _window_title(user32, hwnd: int) -> str:
    try:
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value.strip()
    except Exception:
        return ""


def _process_exe(user32, kernel32, hwnd: int) -> str:
    try:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value)
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        pass
    return ""


def current_app() -> tuple[str, str]:
    """返回 (应用名, 窗口标题)。拿不到就返回 ("桌面", "")。"""
    if os.name != "nt":
        return "桌面", ""
    try:
        user32, kernel32 = _load_libs()
        hwnd = foreground_handle()
        if not hwnd:
            return "桌面", ""
        exe = _process_exe(user32, kernel32, hwnd)
        title = _window_title(user32, hwnd)
        if not exe:
            return (title.split(" - ")[0] if title else "桌面"), title
        stem = exe[:-4] if exe.lower().endswith(".exe") else exe
        name = FRIENDLY.get(stem, stem[:1].upper() + stem[1:] if stem else "桌面")
        return name, title
    except Exception:
        return "桌面", ""


def activate_window(title_or_app: str) -> bool:
    """按标题/应用名模糊匹配并激活窗口。给宏的 k="w" 事件用。

    AI 不能自己查看窗口，但用户已显式选好，回放时按名字把窗口切到前台。
    """
    if os.name != "nt" or not title_or_app:
        return False
    want = str(title_or_app).strip().lower()
    try:
        user32, kernel32 = _load_libs()
        found: list[int] = []
        cb_type = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            title = _window_title(user32, int(hwnd)).lower()
            exe = _process_exe(user32, kernel32, int(hwnd)).lower()
            stem = exe[:-4] if exe.endswith(".exe") else exe
            app = FRIENDLY.get(stem, stem)
            if want in title or want == app.lower() or app.lower() in want:
                found.append(int(hwnd))
            return True

        user32.EnumWindows(cb_type(cb), 0)
        if not found:
            return False
        hwnd = found[0]
        # 无按键切窗：绝不 keybd_event(Alt)，游戏会把它当成自己的热键。
        return _focus_hwnd(user32, kernel32, hwnd)
    except Exception:
        return False


def activate_hwnd(hwnd: int) -> bool:
    """按 HWND 把焦点还给指定窗口。

    热键是在游戏里按的，录制结束就把焦点还回去，绝不能把用户甩回主界面。
    ShowWindow 只在窗口最小化时用；全屏游戏窗口不要动它的显示状态。
    """
    if os.name != "nt" or not hwnd:
        return False
    try:
        user32, kernel32 = _load_libs()
        # 和 activate_window 共用同一条无按键通路：焦点归还也不能按 Alt。
        return _focus_hwnd(user32, kernel32, hwnd)
    except Exception:
        return False


def visible_windows(limit: int = 40) -> list[dict]:
    """列出可见的顶层窗口，给 AI 宏「选择目标窗口」用。

    返回 [{"title":..., "app":..., "handle":...}]，跳过无标题与当前进程。
    AI 不能自己查看窗口，所以必须让用户显式选择并写进提示词。
    """
    if os.name != "nt":
        return []
    out: list[dict] = []
    seen: set[str] = set()
    try:
        user32, kernel32 = _load_libs()
        enum_windows = user32.EnumWindows
        enum_windows.argtypes = [ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND,
                                                    wintypes.LPARAM), wintypes.LPARAM]
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        current_pid = os.getpid()

        def cb(hwnd, _lparam):
            if len(out) >= limit:
                return False
            if not user32.IsWindowVisible(hwnd):
                return True
            title = _window_title(user32, int(hwnd))
            if not title or title in seen:
                return True
            exe = _process_exe(user32, kernel32, int(hwnd))
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == current_pid:
                return True
            stem = exe[:-4] if exe.lower().endswith(".exe") else exe
            name = FRIENDLY.get(stem, stem or title.split(" - ")[0])
            seen.add(title)
            out.append({"title": title, "app": name, "handle": int(hwnd)})
            return True

        cb_type = callback_type(cb)
        enum_windows(cb_type, 0)
    except Exception:
        pass
    return out


def safe_filename(name: str) -> str:
    """去掉文件名里不能用的字符。"""
    bad = '\\/:*?"<>|\n\r\t'
    cleaned = "".join("_" if ch in bad else ch for ch in name).strip()
    return cleaned or "未命名"
