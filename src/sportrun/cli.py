#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一命令行入口：python -m sportrun.cli <command> ... 或安装后运行 sportrun <command> ..."""
import sys

USAGE = """sportrun CLI

用法:
  sportrun api        [--smoke|--registry|--invoke NAME|--call PATH|--run-file FILE]
  sportrun run        [--check|--run|--auto] [--campus shangchuan|wenxiang] [...]
  sportrun morning    [--watch|--test|--now]
  sportrun verify     [--baseline|--compare|--watch SEC]
  sportrun bootstrap  [--check] [--skip-credentials]
  sportrun keys       # 从本机小程序缓存重新提取 datakey/linekey/schoolkey
  sportrun creds      # 通过 WMPFDebugger CDP 重新获取 openid/userid
  sportrun privacy    [--check|--harden|--scrub|--clipboard]  # 本地痕迹最小化/配置加固
  sportrun opsec      [--check|--fix-profile|--audit-verify|--purge|--trace]  # 指纹一致性/审计链/痕迹清理
"""


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(USAGE)
        return 0
    cmd = argv[0]
    rest = argv[1:]
    if cmd == 'api':
        from . import api as mod
    elif cmd == 'run':
        from . import runner as mod
    elif cmd == 'morning':
        from . import morning as mod
    elif cmd == 'verify':
        from . import verify as mod
    elif cmd == 'bootstrap':
        from . import bootstrap as mod
    elif cmd == 'keys':
        from . import keys as mod
    elif cmd == 'creds':
        from . import credentials as mod
    elif cmd == 'privacy':
        from . import privacy as mod
    elif cmd == 'opsec' or cmd == 'trace':
        from . import opsec as mod
    else:
        print('未知命令: %s\n' % cmd + USAGE)
        return 2
    sys.argv = [cmd] + rest
    return mod.main() or 0


if __name__ == '__main__':
    sys.exit(main())
