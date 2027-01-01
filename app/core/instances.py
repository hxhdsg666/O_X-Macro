# -*- coding: utf-8 -*-
"""单实例防误触：Windows 命名管道 QLocalServer / QLocalSocket。

重复启动 huXuh's Macro 时，不新建第二个进程窗口，而是发一条 "activate" 消息
唤起已有主窗口并立即退出。
"""
from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes

from PySide6.QtCore import QIODevice, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

PIPE_NAME = 'huXuh_Macro_Instance'


def send_command(command: str, timeout_ms: int = 120) -> bool:
    """向已有实例发一行命令；对方已监听并收下返回 True。"""
    sock = QLocalSocket()
    try:
        sock.connectToServer(PIPE_NAME, QIODevice.WriteOnly)
        if not sock.waitForConnected(timeout_ms):
            return False
        sock.write((str(command) + '\n').encode('utf-8'))
        sock.flush()
        ok = sock.waitForBytesWritten(timeout_ms)
        sock.disconnectFromServer()
        return ok
    except Exception:
        return False
    finally:
        sock.abort()


def already_running(wait_ms: int = 1600) -> bool:
    """判断主实例是否已在运行。

    主实例刚创建监听但还没进入 app.exec() 的头一秒里无法 accept，
    单次 connect 会超时；按 120ms 重试覆盖这个启动窗口。
    """
    deadline = time.monotonic() + wait_ms / 1000.0
    while True:
        if send_command('activate'):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.06)


class _FindData(ctypes.Structure):
    _fields_ = [
        ('dwFileAttributes', wintypes.DWORD),
        ('ftCreationTime', wintypes.FILETIME),
        ('ftLastAccessTime', wintypes.FILETIME),
        ('ftLastWriteTime', wintypes.FILETIME),
        ('nFileSizeHigh', wintypes.DWORD),
        ('nFileSizeLow', wintypes.DWORD),
        ('dwReserved0', wintypes.DWORD),
        ('dwReserved1', wintypes.DWORD),
        ('cFileName', wintypes.WCHAR * 260),
        ('cAlternateFileName', wintypes.WCHAR * 14),
    ]


def pipe_exists() -> bool:
    if not sys.platform.startswith('win'):
        return False
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.FindFirstFileW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(_FindData)]
    k32.FindFirstFileW.restype = wintypes.HANDLE
    k32.FindClose.argtypes = [wintypes.HANDLE]
    k32.FindClose.restype = wintypes.BOOL
    fd = _FindData()
    h = k32.FindFirstFileW('\\\\.\\pipe\\' + PIPE_NAME, ctypes.byref(fd))
    if h and h != wintypes.HANDLE(-1).value:
        k32.FindClose(h)
        return True
    return False


class InstanceServer(QObject):
    """监听本实例的命名管道，收到 activate / quit 时发信号给主窗处理。"""

    command_received = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_new_connection)
        self.ok = False

    def listen(self) -> bool:
        QLocalServer.removeServer(PIPE_NAME)
        self.ok = bool(self._server.listen(PIPE_NAME))
        return self.ok

    def _on_new_connection(self) -> None:
        while self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            if sock is None:
                continue
            sock.setParent(self)
            sock.readyRead.connect(lambda s=sock: self._read(s))

    def _read(self, sock) -> None:
        data = bytes(sock.readAll()).decode('utf-8', errors='ignore').strip()
        for line in data.splitlines():
            cmd = line.strip()
            if cmd:
                self.command_received.emit(cmd)
        sock.disconnectFromServer()