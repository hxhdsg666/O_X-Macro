# -*- coding: utf-8 -*-
"""跨平台打包脚本：PyInstaller(onedir) → 平台产物。

用法：
    python packaging/build.py                 # 自动检测当前平台
    python packaging/build.py --target win    # 明确指定 Windows
    python packaging/build.py --no-installer  # 只出 onedir，不做 setup.exe

Windows 上若已安装 Inno Setup 6/7，会自动接着生成 setup.exe。
macOS / Linux 产出可直接运行的目录（打包成 .app / AppImage 由 CI 后续处理）。
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / "output"
BUILD = Path(__file__).resolve().parent / "_build"

APP_NAME = "O_X Macro"
MAIN = ROOT / "main.py"
LOGO = ROOT / "app/assets/brand/logo.jpg"
ICON = ROOT / "app/assets/brand/app.ico"
# Inno Setup 向导图片：大图 164x314、小图 55x55（BMP）
WIZARD = ROOT / "app/assets/brand/wizard.bmp"
WIZARD_SMALL = ROOT / "app/assets/brand/wizard_small.bmp"


def _make_image_assets() -> Path | None:
    """用本机品牌头像生成 exe 图标 + 安装向导图片。

    用户抱怨「exe 图标是 Python 的、界面太素」——这里一次性生成：
      - app.ico：圆角头像，做 exe / 快捷方式 / 卸载图标
      - wizard.bmp / wizard_small.bmp：安装向导左右两侧的品牌图
    生成失败不阻断打包（退回默认图标）。
    """
    try:
        import os as _os
        _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtGui import QImage, QPainter, QPainterPath, QPixmap, QColor
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        # QPainter 要有一个 QGuiApplication 才能正常绘制；CI 无显示环境时临时建
        if QApplication.instance() is None:
            QApplication([])
        if not LOGO.exists():
            return None
        src = QImage(str(LOGO))
        if src.isNull():
            return None

        def square_img(size: int, radius: int, bg: QColor | None = None) -> QImage:
            side = min(src.width(), src.height())
            x = (src.width() - side) // 2
            y = (src.height() - side) // 2
            sq = src.copy(x, y, side, side).scaled(
                size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            canvas = QImage(size, size, QImage.Format_ARGB32)
            canvas.fill(bg or Qt.transparent)
            p = QPainter(canvas)
            p.setRenderHint(QPainter.Antialiasing)
            path = QPainterPath()
            path.addRoundedRect(0, 0, size, size, radius, radius)
            p.setClipPath(path)
            p.drawImage(0, 0, sq)
            p.end()
            return canvas

        # exe 图标
        QPixmap.fromImage(square_img(256, 48)).save(str(ICON), "ICO")
        # 向导小图（左上 55x55）
        small = square_img(55, 12, QColor("#1B1B20"))
        small.save(str(WIZARD_SMALL), "BMP")
        # 向导大图（左侧 164x314）：深色底 + 头像居中偏上
        big = QImage(164, 314, QImage.Format_ARGB32)
        big.fill(QColor("#141418"))
        avatar = square_img(140, 30).scaled(140, 140, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p = QPainter(big)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawImage(12, 60, avatar)
        p.setPen(QColor("#C9B8FF"))
        from PySide6.QtGui import QFont
        p.setFont(QFont("Segoe UI", 12))
        p.drawText(0, 230, 164, 40, Qt.AlignHCenter, "O_X Macro")
        p.setPen(QColor("#8B8B95"))
        p.setFont(QFont("Segoe UI", 8))
        p.drawText(0, 268, 164, 30, Qt.AlignHCenter, "Local Macro Studio")
        p.end()
        big.save(str(WIZARD), "BMP")
        return ICON if ICON.exists() else None
    except Exception as exc:
        print(f"Image assets generation skipped: {exc}", flush=True)
        return None


def make_icon() -> Path | None:
    """兼容旧调用名。"""
    return _make_image_assets()


def run(cmd: list[str], **kw) -> None:
    print("\n$ " + " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=ROOT, check=True, **kw)


def find_inno() -> Path | None:
    """按常见安装路径找 Inno Setup 编译器。"""
    candidates = [
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files (x86)\Inno Setup 7\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 7\ISCC.exe"),
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def build_onedir(target: str) -> Path:
    """用 PyInstaller 打 onedir 目录，返回产物目录。"""
    if OUT.exists():
        shutil.rmtree(OUT)
    if BUILD.exists():
        shutil.rmtree(BUILD)
    OUT.mkdir(parents=True)
    BUILD.mkdir(parents=True)

    # 依赖全部收进 _internal 子目录：根目录只剩一个 exe，
    # 不再是一堆 python314.dll / base_library.zip / _bz2.pyd 散在外面的
    # 「Python 项目」样子——这才是市面软件的目录结构。
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onedir", "--windowed", "--contents-directory", "_internal",
        "--name", APP_NAME,
        "--distpath", str(OUT),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
        "--add-data", f"{ROOT / 'app/assets/fonts'}{os.pathsep}app/assets/fonts",
        "--add-data", f"{ROOT / 'app/assets/icons'}{os.pathsep}app/assets/icons",
        "--add-data", f"{ROOT / 'app/assets/brand'}{os.pathsep}app/assets/brand",
        "--add-data", f"{ROOT / 'app/skills'}{os.pathsep}app/skills",
        "--collect-all", "pynput",
    ]
    # Windows 用孩子头像做 exe 图标；其它平台先不带 ico
    if target == "win":
        icon = make_icon()
        if icon is not None:
            cmd += ["--icon", str(icon)]
    cmd.append(str(MAIN))
    run(cmd)
    dist = OUT / APP_NAME
    if not dist.exists():
        raise RuntimeError(f"PyInstaller 产物不存在: {dist}")
    return dist


def build_installer(dist: Path) -> Path | None:
    """Windows 上调用 Inno Setup 生成 setup.exe。"""
    if platform.system() != "Windows":
        print("Non-Windows: skipping setup.exe (built separately in CI)", flush=True)
        return None
    iscc = find_inno()
    if iscc is None:
        print("Inno Setup not found: skipping setup.exe (use --no-installer to skip explicitly)", flush=True)
        return None
    iss = Path(__file__).resolve().parent / "O_X_Macro.iss"
    run([iscc, str(iss), f"/DAppBuildDir={dist}", f"/DAppOutputDir={OUT}"])
    exe = OUT / "O_X_Macro_Setup.exe"
    return exe if exe.exists() else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["auto", "win", "mac", "linux"], default="auto")
    ap.add_argument("--no-installer", action="store_true")
    args = ap.parse_args()

    target = args.target
    if target == "auto":
        sysname = platform.system()
        target = {"Windows": "win", "Darwin": "mac", "Linux": "linux"}.get(sysname, "win")

    print(f"Build target: {target}", flush=True)
    dist = build_onedir(target)
    print(f"onedir output: {dist}", flush=True)

    if not args.no_installer and target == "win":
        exe = build_installer(dist)
        if exe:
            print(f"Installer: {exe}", flush=True)


if __name__ == "__main__":
    main()
