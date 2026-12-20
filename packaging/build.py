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
# Inno Setup 向导图：左侧品牌卡 164x314、右上小图 55x55、纸面背景 596x432。
# 实际按 2 倍画（328x628 / 110x110 / 1192x864），高分屏下文字不发虚。
WIZARD = ROOT / "app/assets/brand/wizard.bmp"
WIZARD_SMALL = ROOT / "app/assets/brand/wizard_small.bmp"
WIZARD_BACK = ROOT / "app/assets/brand/wizard_back.png"
FONT_SANS = ROOT / "app/assets/fonts/NotoSansSC-VF.ttf"
FONT_SERIF = ROOT / "app/assets/fonts/NotoSerifSC-VF.ttf"

# 与 app/theme.py「晨白」主题同色系：暖纸 + 墨 + 钴蓝
PAPER = "#F5F4EF"
INK = "#161616"
COBALT = "#2451D8"
CREAM = "#F5F4EF"


def _make_image_assets() -> Path | None:
    """用本机品牌头像生成 exe 图标 + 安装向导图片。

    设计语言跟主程序 2026 v2 一致（暖纸、墨色、衬线标题、钴蓝点缀）：
      - app.ico：圆角孩子头像，做 exe / 快捷方式 / 卸载图标
      - wizard.bmp：左侧深墨品牌卡（头像 + 衬线标题 + 功能清单）
      - wizard_small.bmp：右上角小头像
      - wizard_back.png：向导正文的暖纸背景（渐变 + 极淡细环 + 纸纹）
    生成失败不阻断打包（退回默认图标/素色向导）。
    """
    try:
        import os as _os
        import random
        _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QPointF, QRectF, Qt
        from PySide6.QtGui import (QColor, QFont, QFontDatabase, QImage,
                                   QLinearGradient, QPainter, QPainterPath,
                                   QPen, QPixmap)
        from PySide6.QtWidgets import QApplication
        # QPainter 要有一个 QGuiApplication 才能正常绘制；CI 无显示环境时临时建
        if QApplication.instance() is None:
            QApplication([])
        if not LOGO.exists():
            return None
        src = QImage(str(LOGO))
        if src.isNull():
            return None

        # 注册仓库自带字体，保证任何机器上向导图里的字都长得一样
        for fp in (FONT_SERIF, FONT_SANS):
            if fp.exists():
                QFontDatabase.addApplicationFont(str(fp))
        fams = set(QFontDatabase.families())
        serif = "Noto Serif SC" if "Noto Serif SC" in fams else "Georgia"
        sans = "Noto Sans SC" if "Noto Sans SC" in fams else "Segoe UI"

        def font(family: str, px: int, weight=QFont.Weight.Normal,
                 spacing: float = 0.0) -> QFont:
            f = QFont(family)
            f.setPixelSize(px)
            f.setWeight(weight)
            if spacing:
                f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
            return f

        def avatar(size: int, radius: int) -> QImage:
            """居中裁成正方形 + 圆角遮罩。"""
            side = min(src.width(), src.height())
            x = (src.width() - side) // 2
            y = (src.height() - side) // 2
            sq = src.copy(x, y, side, side).scaled(
                size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            canvas = QImage(size, size, QImage.Format_ARGB32)
            canvas.fill(Qt.transparent)
            p = QPainter(canvas)
            p.setRenderHint(QPainter.Antialiasing)
            path = QPainterPath()
            path.addRoundedRect(0, 0, size, size, radius, radius)
            p.setClipPath(path)
            p.drawImage(0, 0, sq)
            p.end()
            return canvas

        # ---- exe 图标 ----
        QPixmap.fromImage(avatar(256, 52)).save(str(ICON), "ICO")

        # ---- 左侧品牌卡 328x628（2x of 164x314）----
        W, H = 328, 628
        card = QImage(W, H, QImage.Format_ARGB32)
        card.fill(QColor(INK))
        p = QPainter(card)
        p.setRenderHint(QPainter.Antialiasing)
        grad = QLinearGradient(0, 0, 0, H)
        grad.setColorAt(0.0, QColor("#23211E"))
        grad.setColorAt(0.55, QColor("#181715"))
        grad.setColorAt(1.0, QColor("#0F0F0E"))
        p.fillRect(0, 0, W, H, grad)
        # 极淡的细环，给深色面板一点层次
        p.setPen(QPen(QColor(245, 244, 239, 13), 2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(W * 0.88, H * 0.18), 148, 148)
        p.drawEllipse(QPointF(W * 0.88, H * 0.18), 214, 214)
        # 头像
        p.drawImage((W - 168) // 2, 64, avatar(168, 38))
        # 品牌名（衬线）
        p.setPen(QColor(CREAM))
        p.setFont(font(serif, 46, QFont.Weight.DemiBold))
        p.drawText(QRectF(0, 262, W, 64), Qt.AlignHCenter | Qt.AlignVCenter,
                   "O_X Macro")
        # 副标（拉开字距）
        p.setPen(QColor("#A8A296"))
        p.setFont(font(sans, 17, QFont.Weight.Medium, 4.0))
        p.drawText(QRectF(0, 330, W, 30), Qt.AlignHCenter | Qt.AlignVCenter,
                   "LOCAL MACRO STUDIO")
        p.setPen(QPen(QColor(245, 244, 239, 36), 2))
        p.drawLine(104, 390, 224, 390)
        # 功能清单（4 行收在页脚上方，避免和底部 MIT 小字重叠）
        items = ["Clicker", "Macro Recorder", "Script Library", "AI Macro"]
        y = 406
        p.setFont(font(sans, 22))
        for it in items:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COBALT))
            p.drawEllipse(QPointF(56, y + 15), 4, 4)
            p.setPen(QColor("#D6D2C8"))
            p.drawText(QRectF(74, y, 226, 30), Qt.AlignLeft | Qt.AlignVCenter, it)
            y += 43
        # 底部小字
        p.setPen(QColor("#7B776E"))
        p.setFont(font(sans, 15))
        p.drawText(QRectF(0, H - 42, W, 24), Qt.AlignHCenter | Qt.AlignVCenter,
                   "Open Source · MIT")
        p.end()
        card.save(str(WIZARD), "BMP")

        # ---- 右上小图 110x110（2x of 55x55）----
        small = QImage(110, 110, QImage.Format_ARGB32)
        small.fill(QColor(PAPER))
        p = QPainter(small)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawImage(20, 20, avatar(70, 18))
        p.end()
        small.save(str(WIZARD_SMALL), "BMP")

        # ---- 正文背景 1192x864（2x of 596x432，比例 497:360）----
        BW, BH = 1192, 864
        back = QImage(BW, BH, QImage.Format_ARGB32)
        back.fill(QColor(PAPER))
        p = QPainter(back)
        p.setRenderHint(QPainter.Antialiasing)
        g2 = QLinearGradient(0, 0, BW, BH)
        g2.setColorAt(0.0, QColor("#FAF9F5"))
        g2.setColorAt(0.55, QColor(PAPER))
        g2.setColorAt(1.0, QColor("#EEEBE2"))
        p.fillRect(0, 0, BW, BH, g2)
        # 右下角极淡的同心细环
        cx, cy = BW - 96, BH - 128
        for r in (208, 308, 408):
            p.setPen(QPen(QColor(22, 22, 22, 10), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), r, r)
        # 细纸纹：低透明度的小点，避免大块纯色显得空
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(22, 22, 22, 7))
        rnd = random.Random(20261220)
        for _ in range(1500):
            p.drawEllipse(QPointF(rnd.randrange(0, BW), rnd.randrange(0, BH)), 1, 1)
        p.end()
        back.save(str(WIZARD_BACK), "PNG")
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
    """按常见安装路径找 Inno Setup 编译器（含当前用户安装）。"""
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files (x86)\Inno Setup 7\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 7\ISCC.exe"),
    ]
    if local:
        candidates.insert(0, Path(local) / "Programs/Inno Setup 6/ISCC.exe")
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
