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
  sportrun creds      # 自动检测当前登录微信；变化时切换并录入账号（--detect 只检测）
  sportrun privacy    [--check|--harden|--scrub|--clipboard]  # 本机痕迹最小化
  sportrun opsec      [--check|--fix-profile|--audit-verify|--purge|--trace]  # 指纹/审计/清理
  sportrun account    [show|list|set --openid .. --userid ..|use NAME|import FILE|delete NAME]  # 换账号
    sportrun doctor     # 兼容性体检（微信/WMPF/小程序更新后先跑这个）
  sportrun detect     # 检测全部对象；sportrun detect config/keys/api/... 指定对象
  sportrun repair     # 修复全部对象；sportrun repair config/keys/creds/... 指定对象（兼容 -detect/-repair）
  sportrun db         # 账号数据库：init/info/check/list/show/set/create/rename/transfer/import/export/query
  sportrun multi      # 多账号集中遍历执行跑步任务（自动检测/指定一个/多个/全部）
"""


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ('-h', '--help', 'help'):
        print(USAGE)
        return 0
    if argv and argv[0].lstrip('-') in ('repair', 'detect') and argv[0].startswith('-'):
        argv = [argv[0].lstrip('-')] + argv[1:]
    if argv and argv[0] in ('-V', '--version', 'version'):
        from . import __version__
        print('sportrun-toolkit %s' % __version__)
        return 0
    try:
        if hasattr(sys.stdout, 'reconfigure') and not sys.stdout.isatty():
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
            sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    # 每次启动检查主库/分库一致性；检测/帮助类命令只读检查，不写库
    read_only = bool(argv and argv[0].lstrip('-') in ('detect', 'help', '--help', '-h'))
    try:
        from . import db as dbmod
        report = dbmod.startup_check(apply=not read_only)
        if report.get('warnings'):
            print('[db] 启动检查警告: %s' % '; '.join(report['warnings'][:3]), file=sys.stderr)
    except Exception as e:
        print('[db] 启动检查失败（不影响当前命令）: %s' % e, file=sys.stderr)
    if not argv or argv[0].startswith('-'):
        from . import autoflow as auto
        return auto.main(['auto'] + argv) or 0
    if argv[0] in ('auto', 'init', 'status', 'guide'):
        from . import autoflow as auto
        return auto.main(argv) or 0
    cmd = argv[0]
    rest = argv[1:]
    modules = {'api': 'api', 'run': 'runner', 'morning': 'morning', 'verify': 'verify',
               'bootstrap': 'bootstrap', 'keys': 'keys', 'creds': 'credentials',
               'account': 'accounts', 'doctor': 'doctor',
               'privacy': 'privacy', 'opsec': 'opsec', 'trace': 'opsec', 'db': 'db',
               'multi': 'multirun', 'repair': 'repair', 'detect': 'repair'}
    if cmd not in modules:
        print('未知命令: %s\n' % cmd + USAGE)
        return 2
    if cmd == 'trace':
        rest = ['--trace']
    import importlib
    try:
        mod = importlib.import_module('sportrun.' + modules[cmd])
    except Exception as e:
        print('命令加载失败（可能是依赖缺失）: %s' % e)
        return 3
    old_argv = sys.argv
    try:
        if cmd in ('repair', 'detect'):
            return mod.main([cmd] + rest) or 0
        sys.argv = [cmd] + rest
        return mod.main() or 0
    except SystemExit as e:
        return int(e.code or 0)
    except Exception as e:
        print('命令执行异常: %s' % e)
        return 1
    finally:
        sys.argv = old_argv


if __name__ == '__main__':
    sys.exit(main())
