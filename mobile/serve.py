#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""huXuh's Macro 手机版 · 本地静态服务。

用法：
    python mobile/serve.py            # 0.0.0.0:8765，打印手机可访问的局域网地址
    python mobile/serve.py --port 9000 --open

手机与电脑连同一个 Wi-Fi，用手机浏览器打开打印出的「手机」地址即可；
iPhone / iPad 可「分享 → 添加到主屏幕」，Android Chrome 可「添加到主屏幕」，
像 App 一样全屏运行。"""

from __future__ import annotations

import argparse
import functools
import http.server
import os
import socket
import sys
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        '.js': 'text/javascript; charset=utf-8',
        '.mjs': 'text/javascript; charset=utf-8',
        '.css': 'text/css; charset=utf-8',
        '.html': 'text/html; charset=utf-8',
        '.json': 'application/json; charset=utf-8',
        '.webmanifest': 'application/manifest+json; charset=utf-8',
        '.svg': 'image/svg+xml',
        '.png': 'image/png',
        '.jpg': 'image/jpeg',
    }

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('X-Content-Type-Options', 'nosniff')
        super().end_headers()

    def log_message(self, fmt, *args):
        # 静默常见静态请求，只保留错误，终端输出留给访问地址
        if args and str(args[1]).startswith(('4', '5')):
            super().log_message(fmt, *args)


class QuietServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 80))
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        s.close()


def main() -> int:
    ap = argparse.ArgumentParser(description='huXuh\'s Macro 手机版本地服务')
    ap.add_argument('--port', type=int, default=8765, help='监听端口（默认 8765）')
    ap.add_argument('--host', default='0.0.0.0', help='监听地址（默认 0.0.0.0）')
    ap.add_argument('--open', action='store_true', help='启动后在电脑浏览器打开')
    args = ap.parse_args()

    handler = functools.partial(Handler, directory=ROOT)
    QuietServer.allow_reuse_address = True
    try:
        httpd = QuietServer((args.host, args.port), handler)
    except OSError as exc:
        print(f'无法监听 {args.host}:{args.port}：{exc}', file=sys.stderr)
        return 1
    local = f'http://127.0.0.1:{args.port}/'
    lan = f'http://{lan_ip()}:{args.port}/'
    print('huXuh\'s Macro 手机版')
    print(f'  电脑:  {local}')
    print(f'  手机:  {lan}   （同一 Wi-Fi 下用手机浏览器打开）')
    print('  iPhone / iPad：Safari 分享 → 添加到主屏幕；Android Chrome：菜单 → 添加到主屏幕')
    print('  Ctrl+C 停止')
    if args.open:
        try:
            webbrowser.open(local)
        except Exception:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print('\n已停止')
    finally:
        httpd.server_close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
