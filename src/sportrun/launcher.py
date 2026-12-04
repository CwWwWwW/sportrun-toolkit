#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GUI 启动器：打开本地控制台页面（Release exe 与 sportrun-gui 入口）。"""
import socket, sys, traceback, webbrowser
from pathlib import Path


def _free_port(start=8765):
    for port in range(start, start + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('127.0.0.1', port))
                return port
            except OSError:
                continue
    return start


def _ensure_streams():
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        from .paths import ROOT
        work = ROOT / 'work'
        work.mkdir(parents=True, exist_ok=True)
        fp = open(work / 'gui.log', 'a', encoding='utf-8', buffering=1)
        sys.stdout = fp
        sys.stderr = fp
    except Exception:
        pass


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    _ensure_streams()
    from . import webui
    port = _free_port()
    args = ['--port', str(port)]
    if '--no-browser' not in argv:
        try:
            webbrowser.open('http://127.0.0.1:%d/' % port)
        except Exception:
            pass
    return webui.main(args)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        log = Path('gui_error.log')
        log.write_text(traceback.format_exc(), encoding='utf-8')
        raise
