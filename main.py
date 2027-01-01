# -*- coding: utf-8 -*-
"""huXuh's Macro —— 程序入口（默认单实例）。

用法：python main.py
重复启动只唤起已有主窗口，不会开第二个程序进程。

注意：本程序不做任何驱动级模拟、不做进程注入、不隐藏窗口，
仅通过系统公开的输入接口完成本机桌面自动化。
"""

import os
import sys


def _quiet_media_logs() -> None:
    """静音 QtMultimedia 内置 ffmpeg 解码器的冗余日志（AV_LOG_QUIET = -8）。"""
    try:
        import ctypes
        from pathlib import Path
        import PySide6
        root = Path(PySide6.__file__).resolve().parent
        dlls = list(root.glob('avutil-*.dll'))
        if not dlls:
            return
        lib = ctypes.CDLL(str(dlls[0]))
        lib.av_log_set_level.argtypes = [ctypes.c_int]
        lib.av_log_set_level(-8)
    except Exception:
        pass


_quiet_media_logs()

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from app import __app_name__, __version__, config, icons, motion, theme
from app.core import instances
from app.boot import BootScreen
from app.main_window import MainWindow


def _on_ipc_command(win: MainWindow, cmd: str) -> None:
    if cmd == 'activate':
        win._restore_from_tray()
        try:
            import ctypes
            hwnd = int(win.winId())
            ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
    elif cmd == 'quit':
        win._quit_from_tray()


def main() -> int:
    # 显式声明 PerMonitorV2（-4）：保证 Win32 ClientToScreen / GetClientRect
    # 与 pynput 输入都使用物理像素，不受高 DPI 虚拟化影响（125%/150% 不偏移）。
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            pass
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough,
    )

    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationDisplayName(__app_name__)
    app.setApplicationVersion(__version__)

    # 已有主实例：只发 activate 消息唤起它并立即退出，不加载配置、不挂热键
    if instances.already_running():
        return 0
    inst_server = instances.InstanceServer(app)
    inst_server.listen()
    app._inst_server = inst_server  # 保活到进程结束

    config.invalidate()
    motion.install(app)
    theme.resolve_fonts()
    theme.set_theme(config.get('theme', theme.THEMES[0].key))
    theme.set_custom_accent(str(config.get('accent') or ''))
    app.setWindowIcon(icons.brand_icon())

    boot = BootScreen()
    boot.begin()

    def _build() -> None:
        win = MainWindow()
        win.setWindowIcon(icons.brand_icon())
        inst_server.command_received.connect(lambda cmd: _on_ipc_command(win, cmd))
        boot.set_target(win)
        win.first_ready.connect(lambda: QTimer.singleShot(0, boot.mark_ready))
        win.show()
        QTimer.singleShot(2000, boot.mark_ready)

    QTimer.singleShot(0, _build)
    code = app.exec()
    try:
        config.flush()
    except Exception:
        pass
    return code


if __name__ == '__main__':
    sys.exit(main())