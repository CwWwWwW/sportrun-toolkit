#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一命令行入口：python -m sportrun.cli <command> ... 或安装后运行 sportrun <command> ..."""
import sys

USAGE = """sportrun CLI

日常（推荐，日常只需要第一条）:
  sportrun                          一键自动：按当前时间自动晨跑/健康跑/等待
  sportrun init                     首次配置向导（只问 1-2 个问题）
  sportrun status                   查看当前窗口/账号进度/审计链状态
  sportrun guide                    完整使用引导

高级（一般不用，全部保留）:
  sportrun auto                    显式自动模式（可带 --dry-run/--now/--campus 等）
  sportrun api        [--smoke|--registry|--invoke NAME|--call PATH|--run-file FILE]
  sportrun run        [--check|--run|--auto] [--campus shangchuan|wenxiang] [...]
  sportrun morning    [--watch|--test|--now]
  sportrun verify     [--baseline|--compare|--watch SEC]
  sportrun bootstrap  [--check] [--skip-credentials]
  sportrun keys       # 从本机小程序缓存重新提取 datakey/linekey/schoolkey
  sportrun creds      # 通过 WMPFDebugger CDP 重新获取 openid/userid
  sportrun privacy    [--check|--harden|--scrub|--clipboard]  # 本机痕迹最小化
  sportrun opsec      [--check|--fix-profile|--audit-verify|--purge|--trace]  # 指纹/审计/清理
  sportrun account    [show|list|set --openid .. --userid ..|use NAME|import FILE|delete NAME]  # 换账号
  sportrun web        [--port 8765]  # 本地网页版个人配置/账号管理界面
  sportrun doctor     # 兼容性体检（微信/WMPF/小程序更新后先跑这个）
"""


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ('-h', '--help', 'help'):
        print(USAGE)
        return 0
    if argv and argv[0] in ('-V', '--version', 'version'):
        from . import __version__
        print('sportrun-toolkit %s' % __version__)
        return 0
    if not argv or argv[0].startswith('-'):
        from . import autoflow as auto
        return auto.main(['auto'] + argv) or 0
    if argv[0] in ('auto', 'init', 'status', 'guide'):
        from . import autoflow as auto
        return auto.main(argv) or 0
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
    elif cmd == 'account':
        from . import accounts as mod
    elif cmd == 'web':
        from . import webui as mod
    elif cmd == 'doctor':
        from . import doctor as mod
    elif cmd == 'privacy':
        from . import privacy as mod
    elif cmd == 'opsec':
        from . import opsec as mod
    elif cmd == 'trace':
        from . import opsec as mod
        rest = ['--trace']
    else:
        print('未知命令: %s\n' % cmd + USAGE)
        return 2
    sys.argv = [cmd] + rest
    return mod.main() or 0


if __name__ == '__main__':
    sys.exit(main())
