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
# 自绘一键安装前端的深色流光背景（2x of 740x640）
SETUP_BG = ROOT / "app/assets/brand/setup_bg.png"
# 与 app/theme.py「精密操作台」视觉保持一致：铝灰底 + 石墨品牌卡 + 青柠信号色。
PAPER = "#E5E5E1"
INK = "#1B1D1F"
LIME = "#B8E356"
CREAM = "#EDEAE2"


def _make_image_assets() -> Path | None:
    """用本机孩子照片生成 exe 图标 + 全新排版的安装向导图片。

    视觉语言与主程序「精密操作台」统一（石墨机身、青柠信号色、铝灰底、
    等线标题 + 微软雅黑 UI 正文 + Bahnschrift/Consolas 技术字）：
      - app.ico：圆角孩子头像，做 exe / 快捷方式 / 卸载图标
      - wizard.bmp：左侧全幅小孩照片 + 石墨渐隐 + 启动自检风格排版
      - wizard_small.bmp：右上角圆角小头像
      - wizard_back.png：铝灰操作台底 + 右侧柔化小孩背景 + 细网格与青柠标线
    生成失败不阻断打包（退回默认图标/素色向导）。
    """
    try:
        import os as _os
        import re as _re
        _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QRectF, Qt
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

        # Qt 的 offscreen 平台不会自动加载 Windows 系统字体，必须显式注册字体文件，
        # 否则所有文字都会渲染成空心方块（历史 bug）。
        fonts_dir = Path(_os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        for name in ("msyh.ttc", "msyhbd.ttc", "Deng.ttf", "Dengb.ttf",
                     "bahnschrift.ttf", "consola.ttf"):
            fp = fonts_dir / name
            if fp.exists():
                QFontDatabase.addApplicationFont(str(fp))
        fams = set(QFontDatabase.families())
        display = next((x for x in ("DengXian", "Microsoft YaHei UI", "Segoe UI") if x in fams), "Segoe UI")
        body = next((x for x in ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI") if x in fams), "Segoe UI")
        numeric = next((x for x in ("Bahnschrift", "Consolas", "Segoe UI") if x in fams), "Segoe UI")
        mono = next((x for x in ("Consolas", "Courier New", "Segoe UI") if x in fams), "Segoe UI")

        # 版本号直接取 app/__init__.py，避免向导徽章与程序版本不一致
        init_txt = (ROOT / "app/__init__.py").read_text(encoding="utf-8")
        m = _re.search(r'__version__\s*=\s*"([^"]+)"', init_txt)
        version = m.group(1) if m else "1.2.0"

        def rgba(hex_color: str, alpha: int) -> QColor:
            """带 alpha 的十六进制颜色（PySide6 不接受 QColor(str, alpha)）。"""
            c = QColor(hex_color)
            c.setAlpha(alpha)
            return c

        def font(family: str, px: int, weight=QFont.Weight.Normal,
                 spacing: float = 0.0) -> QFont:
            f = QFont(family)
            f.setPixelSize(px)
            f.setWeight(weight)
            if spacing:
                f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
            return f

        def cover(w: int, h: int) -> QImage:
            """居中裁切照片并铺满指定区域。"""
            side = min(src.width(), src.height())
            x = (src.width() - side) // 2
            y = (src.height() - side) // 2
            return src.copy(x, y, side, side).scaled(
                w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)

        def avatar(size: int, radius: int) -> QImage:
            """居中裁成正方形 + 圆角遮罩。"""
            sq = cover(size, size)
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

        def rounded_panel(p: QPainter, rect: QRectF, radius: float,
                          fill: QColor, stroke: QColor | None = None,
                          stroke_w: float = 1.0) -> None:
            path = QPainterPath()
            path.addRoundedRect(rect, radius, radius)
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawPath(path)
            if stroke is not None:
                p.setPen(QPen(stroke, stroke_w))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)

        # ---- exe 图标 ----
        QPixmap.fromImage(avatar(256, 52)).save(str(ICON), "ICO")

        # ---- 左侧品牌卡 328x628（2x of 164x314）：全幅小孩背景 + 石墨渐隐 ----
        W, H = 328, 628
        card = QImage(W, H, QImage.Format_ARGB32)
        p = QPainter(card)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawImage(0, 0, cover(W, H))
        veil = QLinearGradient(0, 0, W, H)
        veil.setColorAt(0.0, rgba("#1B1D1F", 220))
        veil.setColorAt(0.55, rgba("#1B1D1F", 192))
        veil.setColorAt(1.0, rgba("#141618", 214))
        p.fillRect(0, 0, W, H, veil)

        # 顶部自检状态条
        p.fillRect(24, 32, 8, 8, QColor(LIME))
        p.setPen(QColor(LIME))
        p.setFont(font(mono, 15, QFont.Weight.DemiBold))
        p.drawText(QRectF(42, 18, 186, 36), Qt.AlignLeft | Qt.AlignVCenter,
                   "O_X / BOOT READY")
        rounded_panel(p, QRectF(236, 20, 68, 28), 6,
                      rgba("#141618", 230), QColor("#3A3E42"), 1.5)
        p.setPen(QColor(CREAM))
        p.setFont(font(mono, 14))
        p.drawText(QRectF(236, 20, 68, 28), Qt.AlignHCenter | Qt.AlignVCenter,
                   "v" + version)

        # 主头像：圆角卡片 + 阴影 + 青柠下沿标线
        portrait = QRectF(76, 78, 176, 176)
        shadow = QPainterPath()
        shadow.addRoundedRect(portrait.adjusted(3, 5, 3, 5), 34, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 110))
        p.drawPath(shadow)
        p.drawImage(76, 78, avatar(176, 34))
        p.setPen(QPen(rgba(LIME, 170), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(portrait, 34, 34)
        p.fillRect(76, 266, 46, 3, QColor(LIME))

        # 品牌名 + 副标
        p.setPen(QColor(CREAM))
        p.setFont(font(display, 42, QFont.Weight.DemiBold))
        p.drawText(QRectF(0, 286, W, 66), Qt.AlignHCenter | Qt.AlignVCenter,
                   "O_X Macro")
        p.fillRect(118, 360, 92, 3, QColor(LIME))
        p.setPen(QColor("#A4A199"))
        p.setFont(font(numeric, 15, QFont.Weight.Medium, 2.5))
        p.drawText(QRectF(0, 374, W, 28), Qt.AlignHCenter | Qt.AlignVCenter,
                   "LOCAL MACRO CONSOLE")

        # 功能清单：内嵌石墨面板，青柠方块序号
        rounded_panel(p, QRectF(24, 420, 280, 164), 10,
                      rgba("#141618", 232), QColor("#34383C"), 1.5)
        p.setPen(QColor("#8E8B83"))
        p.setFont(font(mono, 12))
        p.drawText(QRectF(40, 426, 200, 24), Qt.AlignLeft | Qt.AlignVCenter,
                   "MODULES // 04")
        p.fillRect(276, 435, 6, 6, QColor(LIME))
        items = ["Clicker", "Macro Recorder", "Script Library", "AI Macro"]
        for idx, it in enumerate(items):
            y = 456 + 30 * idx
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LIME))
            p.drawRect(42, y + 11, 6, 6)
            p.setPen(QColor("#7E7B73"))
            p.setFont(font(mono, 12))
            p.drawText(QRectF(58, y, 30, 28), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{idx + 1:02d}")
            p.setPen(QColor(CREAM))
            p.setFont(font(body, 18))
            p.drawText(QRectF(94, y, 196, 28), Qt.AlignLeft | Qt.AlignVCenter, it)

        # 页脚
        p.setPen(QColor("#8E8B83"))
        p.setFont(font(mono, 13))
        p.drawText(QRectF(0, 592, W, 24), Qt.AlignHCenter | Qt.AlignVCenter,
                   "OPEN SOURCE · MIT")
        p.end()
        card.save(str(WIZARD), "BMP")

        # ---- 右上小图 110x110（2x of 55x55）----
        small = QImage(110, 110, QImage.Format_ARGB32)
        small.fill(QColor(PAPER))
        p = QPainter(small)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawImage(17, 17, avatar(76, 18))
        p.setPen(QPen(QColor(LIME), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(17, 17, 76, 76), 18, 18)
        p.end()
        small.save(str(WIZARD_SMALL), "BMP")

        # ---- 正文背景 1192x864（2x of 596x432，比例 497:360）----
        BW, BH = 1192, 864
        back = QImage(BW, BH, QImage.Format_ARGB32)
        p = QPainter(back)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(0, 0, BW, BH, QColor(PAPER))
        # 右侧柔化小孩照片背景：左端完全透明，向右渐显（低不透明度，保证文字可读）
        layer = QImage(BW, BH, QImage.Format_ARGB32)
        layer.fill(Qt.transparent)
        pl = QPainter(layer)
        pl.drawImage(0, 0, cover(BW, BH))
        pl.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        fade = QLinearGradient(500, 0, BW, 0)
        fade.setColorAt(0.0, QColor(0, 0, 0, 0))
        fade.setColorAt(0.55, QColor(0, 0, 0, 20))
        fade.setColorAt(1.0, QColor(0, 0, 0, 42))
        pl.fillRect(0, 0, BW, BH, fade)
        pl.end()
        p.drawImage(0, 0, layer)
        # 极淡操作台网格 + 青柠左侧标线，右侧区域保持干净
        p.setPen(QPen(rgba("#1B1D1F", 11), 1))
        for gx in range(328, BW, 56):
            p.drawLine(gx, 0, gx, BH)
        for gy in range(0, BH, 56):
            p.drawLine(328, gy, BW, gy)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(LIME))
        # 青柠标线放在最左外缘 + 页脚标签前，任何页面都不会压到正文
        p.fillRect(0, 0, 6, BH, QColor(LIME))
        p.fillRect(382, 800, 28, 3, QColor(LIME))
        # 左下角技术标识（避开右下按钮区）
        p.setPen(rgba("#1B1D1F", 80))
        p.setFont(font(mono, 14))
        p.drawText(QRectF(382, 812, 330, 30), Qt.AlignLeft | Qt.AlignVCenter,
                   "O_X // LOCAL MACRO CONSOLE")
        p.end()
        back.save(str(WIZARD_BACK), "PNG")
        return ICON if ICON.exists() else None
    except Exception as exc:
        print(f"Image assets generation skipped: {exc}", flush=True)
        return None


def _make_setup_bg() -> Path | None:
    """生成自绘一键安装器的深色流光背景（参考 biubiu 风格，纯图形无文字）。

    深蓝黑底 + 蓝色径向光晕 + 斜向流光丝带 + 极淡孩子照片肌理，
    文字全部由 setup_ui.py 实时绘制，保证任意语言清晰锐利。
    """
    try:
        import os as _os
        _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QPointF, QRectF, Qt
        from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter,
                                   QPainterPath, QPen, QRadialGradient)
        from PySide6.QtWidgets import QApplication
        if QApplication.instance() is None:
            QApplication([])
        W, H = 1480, 1280
        img = QImage(W, H, QImage.Format_ARGB32)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        base = QLinearGradient(0, 0, 0, H)
        base.setColorAt(0.0, QColor("#030612"))
        base.setColorAt(0.5, QColor("#071436"))
        base.setColorAt(1.0, QColor("#040A1D"))
        p.fillRect(0, 0, W, H, base)

        # 两处蓝青径向光晕
        for cx, cy, rad, c0 in (
            (W * 0.72, H * 0.36, W * 0.70, QColor("#1252EC")),
            (W * 0.12, H * 0.88, W * 0.62, QColor("#0041C4")),
        ):
            g = QRadialGradient(QPointF(cx, cy), rad)
            col = QColor(c0); col.setAlpha(150)
            g.setColorAt(0.0, col)
            mid = QColor(c0); mid.setAlpha(52)
            g.setColorAt(0.45, mid)
            end = QColor(c0); end.setAlpha(0)
            g.setColorAt(1.0, end)
            p.fillRect(0, 0, W, H, g)

        # 极淡孩子照片肌理（右下 8% 以内，保持文字区干净）
        if LOGO.exists():
            src = QImage(str(LOGO))
            if not src.isNull():
                side = min(src.width(), src.height())
                photo = src.copy((src.width() - side) // 2, (src.height() - side) // 2,
                                 side, side).scaled(W, H, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                    Qt.TransformationMode.SmoothTransformation)
                layer = QImage(W, H, QImage.Format_ARGB32)
                layer.fill(Qt.GlobalColor.transparent)
                lp = QPainter(layer)
                lp.drawImage(0, 0, photo)
                lp.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
                mask = QLinearGradient(0, 0, W, 0)
                mask.setColorAt(0.0, QColor(0, 0, 0, 0))
                mask.setColorAt(0.45, QColor(0, 0, 0, 8))
                mask.setColorAt(1.0, QColor(0, 0, 0, 22))
                lp.fillRect(0, 0, W, H, mask)
                lp.end()
                p.drawImage(0, 0, layer)

        # 斜向流光丝带：多层宽笔触叠加形成柔和光带
        ribbons = [
            (QPointF(-120, 1120), QPointF(420, 840), QPointF(900, 620), QPointF(1620, 230), "#1876FF", 96),
            (QPointF(-80, 1220), QPointF(480, 960), QPointF(1020, 760), QPointF(1620, 400), "#00CFFF", 52),
            (QPointF(-160, 980), QPointF(360, 760), QPointF(860, 540), QPointF(1580, 120), "#3E92FF", 40),
            (QPointF(80, 1300), QPointF(620, 1080), QPointF(1120, 900), QPointF(1620, 620), "#0058E6", 72),
        ]
        for start, c1, c2, end, color, alpha in ribbons:
            path = QPainterPath(start)
            path.cubicTo(c1, c2, end)
            p.setBrush(Qt.BrushStyle.NoBrush)
            for width, a in ((150, alpha // 7), (92, alpha // 4), (46, alpha // 2), (16, alpha)):
                col = QColor(color); col.setAlpha(a)
                pen = QPen(col, width)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.drawPath(path)

        # 顶部与底部轻压暗，标题栏和协议行更稳
        top = QLinearGradient(0, 0, 0, 120)
        top.setColorAt(0, QColor(0, 0, 0, 120)); top.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(0, 0, W, 120, top)
        p.setPen(Qt.NoPen)
        p.end()
        SETUP_BG.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(SETUP_BG), "PNG")
        return SETUP_BG
    except Exception as exc:
        print(f"Setup background generation skipped: {exc}", flush=True)
        return None


def make_icon() -> Path | None:
    """兼容旧调用名。"""
    res = _make_image_assets()
    _make_setup_bg()
    return res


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
    """Windows 上编译 Inno 静默核心，再打出自绘一键安装器 setup.exe。"""
    if platform.system() != "Windows":
        print("Non-Windows: skipping setup.exe (built separately in CI)", flush=True)
        return None
    iscc = find_inno()
    if iscc is None:
        print("Inno Setup not found: skipping setup.exe (use --no-installer to skip explicitly)", flush=True)
        return None

    # 1) Inno Setup 静默核心：负责文件复制、快捷方式、HKCU Run、卸载器
    iss = Path(__file__).resolve().parent / "O_X_Macro.iss"
    core = OUT / "O_X_Macro_Setup_core.exe"
    run([iscc, str(iss), f"/DAppBuildDir={dist}", f"/DAppOutputDir={OUT}",
         "/DMyOutputBase=O_X_Macro_Setup_core"])
    if not core.exists():
        raise RuntimeError(f"Inno core installer not produced: {core}")

    # 2) PySide6 自绘前端：深色流光、胶囊按钮、协议与自定义设置
    bg = _make_setup_bg()
    ui = Path(__file__).resolve().parent / "setup_ui.py"
    ui_build = BUILD / "ui"
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onefile", "--windowed", "--name", "O_X_Macro_Setup",
        "--distpath", str(OUT),
        "--workpath", str(ui_build),
        "--specpath", str(ui_build),
        "--add-data", f"{core}{os.pathsep}.",
        "--add-data", f"{LOGO}{os.pathsep}.",
        "--add-data", f"{ROOT / 'LICENSE'}{os.pathsep}.",
    ]
    if bg is not None:
        cmd += ["--add-data", f"{bg}{os.pathsep}."]
    if ICON.exists():
        cmd += ["--icon", str(ICON)]
    cmd.append(str(ui))
    run(cmd)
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
