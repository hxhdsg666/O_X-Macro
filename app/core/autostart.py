# -*- coding: utf-8 -*-
"""开机自启动：读写当前用户的 Windows Run 项（不需要管理员权限）。

和安装程序写的是同一个位置：
    HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run  ->  "huXuh's Macro"
安装时勾选「开机自启动」由 Inno Setup 写入；设置页的开关读写同一项，
两边状态一致。卸载时安装程序会清掉这一项。
"""

from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "huXuh's Macro"


def supported() -> bool:
    """当前平台是否支持（仅 Windows 有 Run 注册表项）。"""
    return sys.platform.startswith("win")


def _command() -> str:
    """启动命令：打包后是 exe 本身，开发态回退为 python + main.py。"""
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    main = Path(__file__).resolve().parent.parent.parent / "main.py"
    return f'"{sys.executable}" "{main}"'


def is_enabled() -> bool:
    """Run 项里是否已有自启动记录。"""
    if not supported():
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return bool(str(value).strip())
    except OSError:
        return False
    except Exception:
        return False


def set_enabled(enabled: bool) -> bool:
    """写入 / 删除自启动项；返回是否成功。"""
    if not supported():
        return False
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if enabled:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, _command())
            else:
                try:
                    winreg.DeleteValue(key, VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False
