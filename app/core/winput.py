# -*- coding: utf-8 -*-
"""窗口枚举与「后台投递」输入。

两种回放方式：
  · 全局模式：走 pynput，等价于真实鼠标键盘，会移动指针、抢焦点；
  · 窗口模式：把鼠标键盘消息 PostMessage 给指定窗口，不移动指针、不抢焦点，
    可以一边回放一边干别的（能否被目标程序接受取决于它是否读消息队列，
    走 Raw Input / DirectInput 的游戏可能不响应，这种情况请用全局模式）。

坐标一律用屏幕坐标传入，内部用 ScreenToClient 转成客户区坐标。
"""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
DWMWA_CLOAKED = 14

WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0201, 0x0202
WM_RBUTTONDOWN, WM_RBUTTONUP = 0x0204, 0x0205
WM_MBUTTONDOWN, WM_MBUTTONUP = 0x0207, 0x0208
WM_XBUTTONDOWN, WM_XBUTTONUP = 0x020B, 0x020C
WM_MOUSEWHEEL = 0x020A
WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
WM_CHAR = 0x0102

MK_LBUTTON, MK_RBUTTON, MK_MBUTTON = 0x0001, 0x0002, 0x0010

BUTTON_MSG = {
    "left": (WM_LBUTTONDOWN, WM_LBUTTONUP, MK_LBUTTON, 0),
    "right": (WM_RBUTTONDOWN, WM_RBUTTONUP, MK_RBUTTON, 0),
    "middle": (WM_MBUTTONDOWN, WM_MBUTTONUP, MK_MBUTTON, 0),
    "x1": (WM_XBUTTONDOWN, WM_XBUTTONUP, 0, 1),
    "x2": (WM_XBUTTONDOWN, WM_XBUTTONUP, 0, 2),
}

# 录到的键名 -> 虚拟键码
VK = {
    "space": 0x20, "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "backspace": 0x08,
    "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
    "page_up": 0x21, "page_down": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "shift": 0x10, "shift_l": 0xA0, "shift_r": 0xA1,
    "ctrl": 0x11, "ctrl_l": 0xA2, "ctrl_r": 0xA3,
    "alt": 0x12, "alt_l": 0xA4, "alt_r": 0xA5, "alt_gr": 0xA5,
    "cmd": 0x5B, "cmd_l": 0x5B, "cmd_r": 0x5C,
    "caps_lock": 0x14, "num_lock": 0x90, "scroll_lock": 0x91,
    "print_screen": 0x2C, "pause": 0x13, "menu": 0x5D,
}
for i in range(1, 25):
    VK[f"f{i}"] = 0x6F + i


def vk_of(key: str) -> int:
    key = (key or "").lower()
    if key.startswith("vk"):
        try:
            return int(key[2:])
        except ValueError:
            return 0
    if key in VK:
        return VK[key]
    if len(key) == 1:
        return ord(key.upper())
    return 0


@dataclass
class WindowInfo:
    hwnd: int
    title: str
    process: str

    @property
    def label(self) -> str:
        return self.process or self.title[:24] or "未知窗口"


def _libs():
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    try:
        dwm = ctypes.windll.dwmapi
    except Exception:
        dwm = None
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetDesktopWindow.restype = wintypes.HWND
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                    wintypes.WPARAM, wintypes.LPARAM]
    return user32, kernel32, dwm


# ---------------------------------------------------------------------------
# 真·相对移动：SendInput(MOUSEEVENTF_MOVE)
#
# 这是「游戏里转不动镜头」的根因修复。pynput 的 mouse.move(dx, dy) 在 Windows
# 上走的是 SetCursorPos 绝对定位 —— 它把指针挪到 (dx, dy) 这个屏幕坐标，
# 而 CS2/Valorant 这类 Raw Input 游戏压根不读绝对坐标，所以 dx/dy 只有几十
# 个计数时，鼠标被瞬移到屏幕左上角，视角纹丝不动。
# MOUSEEVENTF_MOVE（不带 ABSOLUTE）投递的是「相对位移增量」，才是 Raw Input
# 认的 delta，视角/压枪才会真的动。这里用标准 Win32 API，不涉及驱动级注入。
# ---------------------------------------------------------------------------
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),   # ULONG_PTR：随指针宽度，64 位必须是 8 字节
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


def relative_move(dx: int, dy: int) -> bool:
    """向系统投递一次真相对鼠标位移，成功返回 True。

    dx>0 右移、dy>0 下移，单位是鼠标计数（Raw Input delta）。
    任何异常都吞掉并降级为 False，绝不让回放线程崩掉。
    """
    try:
        mx = int(round(float(dx)))
        my = int(round(float(dy)))
    except (TypeError, ValueError):
        return False
    if mx == 0 and my == 0:
        return True
    if os.name != "nt":
        return False
    try:
        user32, _, _ = _libs()
        inp = _INPUT()
        inp.type = INPUT_MOUSE
        inp.u.mi.dx = mx
        inp.u.mi.dy = my
        inp.u.mi.dwFlags = MOUSEEVENTF_MOVE    # 关键：不带 MOUSEEVENTF_ABSOLUTE
        # 不用 argtypes + pointer/byref：ctypes.windll.user32 是进程级共享对象，
        # 给它设过 argtypes 后，任何一处遗留的 byref 调用都会抛
        # "argument 2: TypeError: expected LP_INPUT instance instead of pointer to INPUT"，
        # 而这个异常会一路冒泡到回放面板。cast 出来的是货真价实的 LP_INPUT，
        # 清掉进程里残留的 argtypes，让这次调用和以后都不再触发类型检查。
        p_input = ctypes.cast(ctypes.byref(inp), ctypes.POINTER(_INPUT))
        try:
            fn = user32.SendInput
            if getattr(fn, "argtypes", None):
                fn.argtypes = None             # 只在确实被污染过时才清
            sent = fn(1, p_input, ctypes.sizeof(_INPUT))
            return int(sent) == 1
        except Exception:                     # noqa: BLE001
            # 兜底：某些 ctypes 版本不允许给已绑定的 WinDLL 函数清 argtypes。
            # 改用同进程新取的裸函数对象（无 argtypes），彻底绕开类型检查。
            fresh = ctypes.windll.user32.SendInput
            fresh.argtypes = None
            sent = fresh(1, p_input, ctypes.sizeof(_INPUT))
            return int(sent) == 1
    except Exception:                         # noqa: BLE001
        return False


def _title_of(user32, hwnd) -> str:
    try:
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 2)
        user32.GetWindowTextW(hwnd, buf, n + 2)
        return buf.value.strip()
    except Exception:
        return ""


def _process_of(user32, kernel32, hwnd) -> str:
    try:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel32.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                base = os.path.basename(buf.value)
                return base[:-4] if base.lower().endswith(".exe") else base
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        pass
    return ""


def enumerate_windows(skip_pid: int | None = None,
                      include_cloaked: bool = False) -> list[WindowInfo]:
    """列出可见的顶层窗口，按标题去重。

    include_cloaked=True 时把 DWM 标记为隐藏的窗口也列出来 —— 全屏独占游戏
    会把其它窗口标成 cloaked，普通枚举会一只都看不到，用户就没法选目标。
    """
    if os.name != "nt":
        return []
    user32, kernel32, dwm = _libs()
    result: list[WindowInfo] = []
    seen: set[str] = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
                return True
            if dwm is not None and not include_cloaked:
                cloaked = wintypes.DWORD(0)
                dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), DWMWA_CLOAKED,
                                          ctypes.byref(cloaked), ctypes.sizeof(cloaked))
                if cloaked.value:
                    return True
            title = _title_of(user32, hwnd)
            if not title:
                return True
            if title in seen:
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if skip_pid and pid.value == skip_pid:
                return True
            seen.add(title)
            result.append(WindowInfo(int(hwnd), title, _process_of(user32, kernel32, hwnd)))
        except Exception:
            pass
        return True

    try:
        user32.EnumWindows(_cb, 0)
    except Exception:
        return []
    result.sort(key=lambda w: (w.process.lower(), w.title.lower()))
    return result


def foreground_window() -> WindowInfo | None:
    """把当前前台窗口变成可直接选中的 WindowInfo。

    用户在游戏里按热键时，这个窗口就是他真正想绑定的目标。Qt 弹窗会抢焦点，
    所以必须在弹窗之前抓；拿到 HWND 后标题/进程还能从系统读出来。
    """
    if os.name != "nt":
        return None
    user32, kernel32, _ = _libs()
    try:
        hwnd = int(user32.GetForegroundWindow())
    except Exception:
        return None
    if not hwnd:
        return None
    return WindowInfo(hwnd, _title_of(user32, hwnd), _process_of(user32, kernel32, hwnd))


def window_at_point(x: int, y: int) -> WindowInfo | None:
    """屏幕坐标下面的顶层窗口，给「屏幕拾取」用。"""
    if os.name != "nt":
        return None
    user32, kernel32, _ = _libs()
    try:
        user32.WindowFromPoint.argtypes = [wintypes.POINT]
        user32.WindowFromPoint.restype = wintypes.HWND
        hwnd = int(user32.WindowFromPoint(wintypes.POINT(int(x), int(y))))
        # 点到子控件时上溯到顶层窗口，否则绑到按钮/文本框这种短命 HWND
        while hwnd:
            parent = int(user32.GetParent(wintypes.HWND(hwnd)))
            desktop = int(user32.GetDesktopWindow())
            if not parent or parent == desktop:
                break
            hwnd = parent
    except Exception:
        return None
    if not hwnd:
        return None
    return WindowInfo(hwnd, _title_of(user32, hwnd), _process_of(user32, kernel32, hwnd))


def window_alive(hwnd: int) -> bool:
    if os.name != "nt" or not hwnd:
        return False
    try:
        user32, _, _ = _libs()
        return bool(user32.IsWindow(wintypes.HWND(int(hwnd))))
    except Exception:
        return False


class WindowTarget:
    """向指定窗口后台投递输入。"""

    def __init__(self, hwnd: int, title: str = "", process: str = ""):
        self.hwnd = int(hwnd)
        self.title = title
        self.process = process
        self._user32, _k, _d = _libs()
        self._last_down = ""

    # ------------------------------------------------------------------
    def alive(self) -> bool:
        try:
            return bool(self._user32.IsWindow(wintypes.HWND(self.hwnd)))
        except Exception:
            return False

    def is_minimized(self) -> bool:
        try:
            return bool(self._user32.IsIconic(wintypes.HWND(self.hwnd)))
        except Exception:
            return False

    def _client(self, hwnd: int, sx: int, sy: int) -> tuple[int, int]:
        pt = wintypes.POINT(int(sx), int(sy))
        try:
            self._user32.ScreenToClient(wintypes.HWND(int(hwnd)), ctypes.byref(pt))
        except Exception:
            return int(sx), int(sy)
        return pt.x, pt.y

    def _route_hwnd(self, sx: int, sy: int) -> tuple[int, int, int]:
        """把屏幕坐标路由到目标窗口内部真正接收鼠标的子控件句柄。

        以前直接 PostMessage 给顶层 hwnd：对 QQ/自绘框架，顶层窗口不会把
        投递进来的鼠标消息转给聊天框输入子控件，结果就是「点不中输入框」。
        这里用 ChildWindowFromPointEx 逐级向下找到叶子子窗口，再换算成
        该子窗口自己的客户区坐标投递。返回 (目标句柄, cx, cy)。
        """
        hwnd = self.hwnd
        u = self._user32
        try:
            u.ChildWindowFromPointEx.argtypes = [
                wintypes.HWND, wintypes.POINT, wintypes.UINT]
            u.ChildWindowFromPointEx.restype = wintypes.HWND
        except Exception:
            pass
        for _ in range(8):
            cx, cy = self._client(hwnd, sx, sy)
            try:
                child = int(u.ChildWindowFromPointEx(
                    wintypes.HWND(int(hwnd)), wintypes.POINT(int(cx), int(cy)), 0x0006) or 0)
            except Exception:
                child = 0
            if not child or child == hwnd:
                break
            hwnd = child
        cx, cy = self._client(hwnd, sx, sy)
        return hwnd, cx, cy

    @staticmethod
    def _pack(x: int, y: int) -> int:
        # LPARAM 低 16 位为 x、高 16 位为 y，负数用补码表示，不能简单截成无符号上限
        xw = int(x) & 0xFFFF
        yw = int(y) & 0xFFFF
        return (yw << 16) | xw

    def _post(self, msg: int, wparam: int, lparam: int) -> None:
        try:
            self._user32.PostMessageW(wintypes.HWND(self.hwnd), msg, wparam, lparam)
        except Exception:
            pass

    # ------------------------------------------------------------------
    def _post_to(self, hwnd: int, msg: int, wparam: int, lparam: int) -> None:
        try:
            self._user32.PostMessageW(wintypes.HWND(int(hwnd)), msg, wparam, lparam)
        except Exception:
            pass

    def move(self, sx: int, sy: int) -> None:
        hwnd, cx, cy = self._route_hwnd(sx, sy)
        self._post_to(hwnd, WM_MOUSEMOVE, 0, self._pack(cx, cy))

    def move_by(self, dx: int, dy: int) -> None:
        """相对移动：按当前客户区坐标加增量投递 WM_MOUSEMOVE（尽力而为）。"""
        try:
            pt = wintypes.POINT(0, 0)
            self._user32.GetCursorPos(ctypes.byref(pt))
            hwnd, cx, cy = self._route_hwnd(int(pt.x), int(pt.y))
            self._post_to(hwnd, WM_MOUSEMOVE, 0,
                          self._pack(cx + int(dx), cy + int(dy)))
        except Exception:
            pass

    def click(self, sx: int, sy: int, button: str, down: bool) -> None:
        hwnd, cx, cy = self._route_hwnd(sx, sy)
        msg_down, msg_up, mk, xbtn = BUTTON_MSG.get(button, BUTTON_MSG["left"])
        lparam = self._pack(cx, cy)
        if xbtn:
            wparam = (xbtn << 16) | (mk if down else 0)
            self._post_to(hwnd, msg_down if down else msg_up, wparam, lparam)
            return
        # 先补一个移动，某些程序只认最后一次移动后的坐标
        self._post_to(hwnd, WM_MOUSEMOVE, 0, lparam)
        self._post_to(hwnd, msg_down if down else msg_up, mk if down else 0, lparam)

    def scroll(self, sx: int, sy: int, dx: int, dy: int) -> None:
        hwnd, _cx, _cy = self._route_hwnd(sx, sy)
        # 注意：WM_MOUSEWHEEL 的 lparam 按规范必须是「屏幕坐标」
        screen_pt = self._pack(sx, sy)
        if dy:
            delta = int(dy) * 120
            wparam = ((delta & 0xFFFF) << 16)
            self._post_to(hwnd, WM_MOUSEWHEEL, wparam, screen_pt)
        if dx:
            delta = int(dx) * 120
            wparam = ((delta & 0xFFFF) << 16)
            self._post_to(hwnd, 0x020E, wparam, screen_pt)   # WM_MOUSEHWHEEL

    def key(self, name: str, down: bool) -> None:
        vk = vk_of(name)
        if not vk:
            return
        try:
            scan = self._user32.MapVirtualKeyW(vk, 0)
        except Exception:
            scan = 0
        lparam = (scan << 16) | (1 if down else 0xC0000001)
        self._post(WM_KEYDOWN if down else WM_KEYUP, vk, lparam)


def resolve_target(spec: dict | None):
    """按存下来的 HWND/标题/进程名找回窗口；找不到返回 None（外部退化为全局模式）。

    HWND 命中最快也最准，但窗口关掉重开后 HWND 会变，所以仍保留标题/进程兜底。
    枚举时把 cloaked 窗口一起纳入：全屏独占游戏启动后普通枚举可能一只都看不到。
    """
    if not spec or spec.get("kind") != "window":
        return None
    hwnd = _as_hwnd(spec.get("hwnd"))
    title = (spec.get("title") or "").strip()
    process = (spec.get("process") or "").strip()
    if hwnd and window_alive(hwnd) and (title or process):
        user32, kernel32, _ = _libs()
        now_title = _title_of(user32, hwnd)
        now_proc = _process_of(user32, kernel32, hwnd)
        # HWND 会被 Windows 回收给别的窗口；标题/进程对不上就不能直接用
        if (not title or now_title == title) and (not process or now_proc == process):
            return WindowTarget(hwnd, now_title, now_proc)
    windows = enumerate_windows(include_cloaked=True)
    if title:
        for w in windows:
            if w.title == title:
                return WindowTarget(w.hwnd, w.title, w.process)
    if process:
        for w in windows:
            if w.process == process:
                return WindowTarget(w.hwnd, w.title, w.process)
    return None


def _as_hwnd(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def absolute_move(x: int, y: int) -> bool:
    """把系统指针定位到屏幕物理坐标（仅用于回放前的轨迹重锚）。

    这里故意不碰 SendInput：SetCursorPos 是绝对定位的正规用法，
    桌面软件认它；游戏 Raw Input 不认绝对坐标，所以重锚对游戏无副作用。
    任何异常都吞掉降级，绝不让回放线程崩掉。
    """
    try:
        mx, my = int(round(float(x))), int(round(float(y)))
    except (TypeError, ValueError):
        return False
    try:
        user32, _, _ = _libs()
        user32.SetCursorPos.argtypes = [wintypes.INT, wintypes.INT]
        user32.SetCursorPos.restype = wintypes.BOOL
        return bool(user32.SetCursorPos(mx, my))
    except Exception:                         # noqa: BLE001
        return False
