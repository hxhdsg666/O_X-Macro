# -*- coding: utf-8 -*-
"""O_X 宏 —— 程序入口。

用法：
    python main.py

注意：本程序不做任何驱动级模拟、不做进程注入、不隐藏窗口，
仅通过系统公开的输入接口完成本机桌面自动化。
"""

import sys


def _quiet_media_logs() -> None:
    """静音 QtMultimedia 内置 ffmpeg 解码器的冗余日志（av1/h264 MFT 等）。

    这些是解码器尝试不同后端时打印到 stderr 的调试信息，不是程序错误，
    但控制台里一片红会让用户以为崩溃。AV_LOG_QUIET = -8。
    """
    try:
        import ctypes
        from pathlib import Path
        import PySide6
        root = Path(PySide6.__file__).resolve().parent
        dlls = list(root.glob("avutil-*.dll"))
        if not dlls:
            return
        lib = ctypes.CDLL(str(dlls[0]))
        lib.av_log_set_level.argtypes = [ctypes.c_int]
        lib.av_log_set_level(-8)
    except Exception:
        pass


_quiet_media_logs()

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QSplashScreen

from app import __app_name__, __version__, config, icons, theme
from app.boot import BootScreen
from app.main_window import MainWindow


def _splash() -> QSplashScreen | None:
    """启动加载页：构建主窗期间给用户即时反馈，构建完立即关闭。

    已改用 app.boot.BootScreen 的刀光动画，这里保留函数只为
    旧调用方兜底，不再使用。
    """
    return None


def main() -> int:
    # 高分屏：不做整数取整，125% 缩放时保持像素级一致
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationDisplayName(__app_name__)
    app.setApplicationVersion(__version__)

    theme.resolve_fonts()
    # 先按上次保存的主题发布颜色，再生成样式表，否则首帧会是默认配色
    theme.set_theme(config.get("theme", theme.THEMES[0].key))
    # 启动动画与主窗用同一套强调色（之前自定义主色要到主窗构造时才生效）
    theme.set_custom_accent(str(config.get("accent") or ""))
    # 不再对 QApplication 设全局样式表：那会遍历所有控件重算样式，
    # 实测启动要 1~4 秒；主窗自己 setStyleSheet 效果一致且只算一次。
    app.setWindowIcon(icons.make_icon("macro", theme.ACCENT, 64))

    # ---- 启动动画层：先盖住屏幕，主窗口在它下面构建 ----
    boot = BootScreen()
    boot.begin()

    def _build() -> None:
        """主窗口构建 + 首屏渲染放在一起，构建完通知动画层收尾。"""
        win = MainWindow()
        # 动画层要抓真实窗口的画面做「劈开后露出的程序」，
        # 所以必须把窗口交给它 —— 否则裂缝里透出的是桌面。
        boot.set_target(win)
        # 首屏真正画出来的那一刻再收尾动画，抓到的画面才不是空白
        win.first_ready.connect(lambda: QTimer.singleShot(0, boot.mark_ready))
        win.show()
        # 兜底：万一首屏信号没来（异常路径），2 秒后也强制收尾，
        # 否则启动动画会一直挂在屏幕上挡住界面。
        QTimer.singleShot(2000, boot.mark_ready)

    QTimer.singleShot(0, _build)
    code = app.exec()
    # 配置是合并写盘的，事件循环退出后兜底再刷一次
    # （正常关窗时 closeEvent 已经刷过，这里是异常退出路径的保险）
    try:
        config.flush()
    except Exception:
        pass
    return code


if __name__ == "__main__":
    sys.exit(main())
