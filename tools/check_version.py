#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""版本一致性校验：__init__ / pyproject / release_notes。

用法: python tools/check_version.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _version_from(path, pattern, label):
    text = path.read_text(encoding='utf-8')
    match = re.search(pattern, text, re.M)
    if not match:
        raise SystemExit('无法从 %s 读取版本（%s）' % (path.relative_to(ROOT), label))
    return match.group(1)


def main():
    init = _version_from(ROOT / 'src' / 'sportrun' / '__init__.py',
                         r'__version__\s*=\s*["\']([^"\']+)["\']', '__version__')
    pyproject = _version_from(ROOT / 'pyproject.toml',
                              r'^version\s*=\s*["\']([^"\']+)["\']', 'project.version')
    notes = _version_from(ROOT / 'release_notes.md',
                          r'^## SportRun Toolkit v([0-9.]+)', 'release_notes')
    print('__init__      :', init)
    print('pyproject     :', pyproject)
    print('release_notes :', notes)
    if len({init, pyproject, notes}) != 1:
        print('version mismatch; sync versions and retry', file=sys.stderr)
        return 1
    print('version_ok:', init)
    return 0


if __name__ == '__main__':
    sys.exit(main())
