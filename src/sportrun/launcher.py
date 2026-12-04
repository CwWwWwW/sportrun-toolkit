#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GUI 启动器：打开本地控制台页面（Release exe 与 sportrun-gui 入口）。"""
import socket, sys, traceback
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


class _RotatingWriter:
    def __init__(self, path, max_bytes=5 * 1024 * 1024, backups=3):
        self.path = path
        self.max_bytes = max_bytes
        self.backups = backups
        self.fp = open(path, 'a', encoding='utf-8', errors='replace', buffering=1)

    def _rotate(self):
        try:
            self.fp.close()
        except Exception:
            pass
        try:
            for i in range(self.backups - 1, 0, -1):
                src = self.path.with_name(self.path.name + '.%d' % i)
                dst = self.path.with_name(self.path.name + '.%d' % (i + 1))
                if src.exists():
                    dst.unlink(missing_ok=True)
                    src.rename(dst)
            if self.path.exists():
                self.path.replace(self.path.with_name(self.path.name + '.1'))
        except Exception:
            pass
        self.fp = open(self.path, 'a', encoding='utf-8', errors='replace', buffering=1)

    def write(self, text):
        try:
            self.fp.write(text)
            if self.fp.tell() > self.max_bytes:
                self._rotate()
        except Exception:
            pass

    def flush(self):
        try:
            self.fp.flush()
        except Exception:
            pass

    def isatty(self):
        return False


def _ensure_streams():
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        from .paths import ROOT
        work = ROOT / 'work'
        work.mkdir(parents=True, exist_ok=True)
        writer = _RotatingWriter(work / 'gui.log')
        sys.stdout = writer
        sys.stderr = writer
    except Exception:
        pass


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    _ensure_streams()
    from . import webui
    port = _free_port()
    args = ['--port', str(port)]
    if '--no-browser' in argv:
        args.append('--no-browser')
    return webui.main(args)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        log = Path('gui_error.log')
        log.write_text(traceback.format_exc(), encoding='utf-8')
        raise
