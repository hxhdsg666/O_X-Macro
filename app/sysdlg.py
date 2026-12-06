# -*- coding: utf-8 -*-
"""系统自带对话框的本地化。

Qt 的 QColorDialog / QFileDialog 里写死了一批英文标签（Basic colors、
Alpha channel:、File name:…），不处理的话中文模式下满屏英文，
英文模式下窗口标题又还是中文。这里做统一处理：

- 中文模式：把 Qt 内置英文标签换成中文；
- 英文模式：Qt 内置标签本来就是英文，只需要把我们自己的标题翻译掉，
  以及把可能残留的中文（例如自定义的过滤器说明）翻成英文。

所有文件对话框统一用 DontUseNativeDialog —— 原生对话框跟随系统语言，
不受程序语言控制，用户在英文界面里点「导出」却弹出中文系统框，
正是「这里也没弄到当前语言」的来源。
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractButton, QCheckBox, QComboBox, QDialog, QFileDialog, QLabel,
    QLineEdit, QWidget,
)

from . import i18n

# Qt 内置英文标签 -> 中文。
# 键统一去掉结尾冒号（QColorDialog 的是 "Alpha channel:"，
# QFileDialog 的是 "File name:"），匹配时两边都归一化。
_QT_EN_TO_ZH = {
    # QColorDialog
    "Basic colors": "基本颜色",
    "Custom colors": "自定义颜色",
    "Pick Screen Color": "屏幕取色",
    "Add to Custom Colors": "添加到自定义颜色",
    "Hue": "色相",
    "Sat": "饱和度",
    "Val": "明度",
    "Red": "红",
    "Green": "绿",
    "Blue": "蓝",
    "Alpha channel": "透明度",
    "HTML": "HTML",
    "OK": "确定",
    "Cancel": "取消",
    "Cancel &Set": "取消",
    # QFileDialog
    "File name": "文件名",
    "Files of type": "文件类型",
    "Look in": "位置",
    "Save": "保存",
    "Open": "打开",
    "Directory": "文件夹",
    "File": "文件",
    "Files": "文件",
    "Save File": "保存文件",
    "Open File": "打开文件",
    "Choose a File": "选择文件",
    "Choose a Directory": "选择文件夹",
    "New Folder": "新建文件夹",
    "Show Hidden Files": "显示隐藏文件",
    "Show Shortcuts in File Dialog": "在文件对话框中显示快捷方式",
    "Do not show this again": "不再显示",
    "New Folder": "新建文件夹",
    "Delete": "删除",
    "Rename": "重命名",
    "Create New Folder": "新建文件夹",
    "Size": "大小",
    "Type": "类型",
    "Date Modified": "修改日期",
    "Name": "名称",
    "None": "无",
    "All Files": "所有文件",
}


def _norm(text: str) -> str:
    """归一化：去掉 & 快捷键标记、结尾冒号、首尾空白。"""
    s = str(text or "").strip()
    s = s.replace("&", "")
    s = s.rstrip(":：").strip()
    return s


def _collect(dlg: QWidget) -> list:
    """对话框里所有可能带文字的控件。"""
    out: list = []
    for cls in (QLabel, QAbstractButton, QCheckBox, QLineEdit):
        out.extend(dlg.findChildren(cls))
    out.extend(dlg.findChildren(QComboBox))
    return out


def localize_dialog(dlg: QWidget) -> None:
    """把一个系统对话框的文字按当前界面语言改写。"""
    if dlg is None:
        return
    en = i18n.is_en()

    # 1) 窗口标题：QColorDialog 的标题是我们自己设的中文，必须翻译。
    try:
        title = dlg.windowTitle()
        if title:
            new = i18n.t(title)
            if new != title:
                dlg.setWindowTitle(new)
    except Exception:
        pass

    # 2) 内部标签
    for w in _collect(dlg):
        try:
            if isinstance(w, QComboBox):
                for i in range(w.count()):
                    item = w.itemText(i)
                    new = _translate_item(item, en)
                    if new != item:
                        w.setItemText(i, new)
                continue
            if isinstance(w, QLineEdit):
                ph = w.placeholderText()
                if ph:
                    new = i18n.t(ph)
                    if new != ph:
                        w.setPlaceholderText(ph)
                continue
            text = w.text()
            if not text:
                continue
            new = _translate_item(text, en)
            if new != text:
                if isinstance(w, QAbstractButton):
                    w.setText(new)
                elif isinstance(w, QLineEdit):
                    # QLineEdit 里的 "&" 是助记符，翻译后要保留
                    w.setText(new)
                else:
                    w.setText(new)
        except Exception:
            continue


def _translate_item(text: str, en: bool) -> str:
    """翻译一个系统控件文本。"""
    if not text:
        return text
    if not en:
        # 中文模式：Qt 内置英文 -> 中文
        key = _norm(text)
        zh = _QT_EN_TO_ZH.get(key)
        if zh is None:
            return text
        # 原文带冒号时，译文也保留冒号
        if text.rstrip().endswith((":", "：")):
            zh = zh + "："
        return zh
    # 英文模式：Qt 内置标签本来就是英文，只处理我们自己的中文
    return i18n.t(text)


def make_file_dialog(parent, mode: str, title: str, directory: str = "",
                     filters: str = "") -> QFileDialog:
    """构造一个已本地化的文件对话框。

    mode: "save" | "open" | "open_files" | "dir"
    统一 DontUseNativeDialog：原生框跟随系统语言，程序语言管不到。
    """
    if mode == "save":
        dlg = QFileDialog(parent, title, directory, filters)
        dlg.setAcceptMode(QFileDialog.AcceptSave)
        dlg.setFileMode(QFileDialog.AnyFile)
    elif mode == "open_files":
        dlg = QFileDialog(parent, title, directory, filters)
        dlg.setFileMode(QFileDialog.ExistingFiles)
    elif mode == "dir":
        dlg = QFileDialog(parent, title, directory)
        dlg.setFileMode(QFileDialog.Directory)
        dlg.setOption(QFileDialog.ShowDirsOnly, True)
    else:
        dlg = QFileDialog(parent, title, directory, filters)
        dlg.setFileMode(QFileDialog.ExistingFile)
    dlg.setOption(QFileDialog.DontUseNativeDialog, True)
    dlg.setOption(QFileDialog.DontConfirmOverwrite, False)
    # 文件列表是英文时点开也没关系，标签本地化就够了
    localize_dialog(dlg)
    return dlg


__all__ = ["localize_dialog", "make_file_dialog", "QDialog"]
