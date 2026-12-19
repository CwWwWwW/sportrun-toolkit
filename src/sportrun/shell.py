#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SportRun 交互式命令行。

启动：sportrun
进入后直接输入命令（不需要再次输入 sportrun 前缀），例如：
  help
  detect
  run check
帮助模板与命令元数据在 cli_help.py（参考 ruff/uv/cargo/git 等热门 CLI）。
"""
import os
import shlex
import sys

from . import cli_help


NEXT_HINTS = {
    'detect': '下一步：有失败项运行 repair；没有失败项可 status 或 db info。',
    'repair': '下一步：再运行 detect 复核；数据库问题可 db check。',
    'bootstrap': '下一步：detect 复核环境；缺凭据运行 creds sync。',
    'guide': '下一步：init 配置基础项，然后 detect。',
    'init': '下一步：detect 检查环境；run check 看时间窗。',
    'creds detect': '下一步：creds sync 同步到 config/数据库。',
    'creds sync': '下一步：db info 确认账号；multi plan 预演多账号。',
    'db init': '下一步：account list 查看账号；group create 建分组。',
    'db export': '下一步：保存好 JSON；迁移到新机器用 db import-json。',
    'db check': '下一步：db info / detect db 复核；有警告按提示处理。',
    'db active': '下一步：status / run check；运行前确认微信已登录且小程序已打开。',
    'db info': '下一步：account list 查看账号；迁移前先 db backup/export。',
    'db list': '下一步：db show --account 别名 看详情；db active 切换；multi plan 预演。',
    'db show': '下一步：db set 修改字段；db active 切号；multi plan 预演。',
    'db set': '下一步：db show 复查；db check 一致性检查。',
    'db query': '下一步：db export 备份；修改用 db set（query 只读）。',
    'status': '下一步：run check 看跑步窗口；db info 看账号；detect 体检。',
    'run check': '下一步：窗口内 run start；或 run auto 让程序等待窗口。',
    'run start': '下一步：verify compare 核对服务端；db show 查看落库。',
    'run auto': '后台模式可按当前时间自动执行；退出后可用 status 查看。',
    'auto': '下一步：自动模式会按时间窗执行/等待；退出后可用 status 查看。',
    'multi': '下一步：status / db show 核对结果；真实跨账号需人工切微信。',
    'morning': '下一步：未刷卡会跳过；刷卡后重试 morning watch。',
    'verify': '下一步：db show 与 status 交叉核对。',
    'api': '下一步：api smoke 全量自检；失败先 detect/repair。',
    'doctor': '下一步：有异常运行 detect 定位，再 repair。',
    'privacy': '下一步：privacy harden 收紧权限；opsec verify 验证审计。',
    'opsec': '下一步：需要彻底清理用 opsec purge（危险）；审计断链用 repair audit --force。',
    'keys': '下一步：detect keys 复核；仍缺则 bootstrap。',
    'account': '下一步：account list --canonical 看主库；account discover 发现当前微信账号。',
    'group': '下一步：group list 查看分组；group add 加入账号；multi --group 只遍历该组。',
    'db reconcile': '下一步：db verify / db info 复核；分组问题用 group list 查看。',
    'flows': '流程包含多个阶段；可逐条执行，也可按推荐顺序复制命令。',
    'help': '输入 help <命令> 查看详情；输入 help 返回命令列表。',
}


def print_flows(stream=None):
    cli_help.print_flows(stream)


def print_menu(stream=None):
    cli_help.print_help(stream)


def print_command_help(name, stream=None):
    return cli_help.print_command_help(name, stream)


def _split(line):
    lex = shlex.shlex(line, posix=False)
    lex.whitespace_split = True
    lex.commenters = ''
    tokens = list(lex)
    cleaned = []
    for tok in tokens:
        if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'"):
            tok = tok[1:-1]
        cleaned.append(tok)
    return cleaned


def _hint(tokens, rc):
    if not tokens:
        return
    try:
        normalized = cli_help.normalize_argv(tokens)
    except Exception:
        normalized = tokens
    for candidate in (' '.join(normalized), ' '.join(tokens), normalized[0], tokens[0]):
        if candidate in NEXT_HINTS:
            print('提示：%s' % NEXT_HINTS[candidate])
            return


def _banner():
    from . import __version__
    print('=' * 72)
    print('SportRun %s 交互界面（命令不需要 sportrun 前缀）' % __version__)
    print('输入 help 查看命令列表，flows 查看跨阶段流程，exit 退出。')
    try:
        from . import db
        snap = db.read_snapshot()
        if snap.get('exists'):
            print('数据库：%s 个账号 / %s 个分组 / %s 条跑步记录' % (
                snap.get('accounts', 0), snap.get('groups', 0), snap.get('runs', 0)))
        else:
            print('数据库：尚未创建；输入 db init 创建 canonical 数据库。')
        rows = db.list_accounts('master') if snap.get('exists') else []
        active = next((r for r in rows if r.get('active')), None)
        if active:
            print('当前账号：%s' % (active.get('alias') or (active.get('openid') or '')[-6:]))
    except Exception:
        pass
    print('=' * 72)


def _ctx():
    try:
        from . import db
        rows = db.list_accounts('master')
        active = next((r for r in rows if r.get('active')), None)
        if active:
            return '[%s]> ' % (active.get('alias') or (active.get('openid') or '')[-6:])
    except Exception:
        pass
    return '> '


def main(argv=None, startup=True):
    from . import cli
    cli._prepare_io()
    if argv:
        # 兼容 sportrun shell 之后的参数：直接执行一次后退出
        return cli.dispatch(list(argv), startup=True)
    if startup:
        try:
            from . import db
            report = db.startup_check(apply=True)
            for warning in report.get('warnings') or []:
                print('[db] 启动检查警告: %s' % warning, file=sys.stderr)
        except Exception as e:
            print('[db] 启动检查失败（不影响命令）: %s' % e, file=sys.stderr)
        try:
            from . import db, device
            active = next((r for r in db.list_accounts('master') if r.get('active')), None)
            if active and device.is_device_setup_required(active) and sys.stdin.isatty():
                alias = active.get('alias') or active.get('openid')
                try:
                    from . import proxy_bridge
                    proxy_bridge.begin_command()
                    proxy_bridge.require_scope('device')
                except Exception as exc:
                    print('[proxy] 当前账号要先通过本机端口门禁: %s' % exc)
                    print('[proxy] 请运行: sportrun proxy setup')
                else:
                    print('[device] 当前账号尚未完成设备选项解析，固定进入解析流程。')
                    from . import device_cli
                    device_cli.main(['resolve', '--account', alias])
        except Exception as e:
            print('[device] 设备解析入口失败: %s' % e, file=sys.stderr)
    _banner()
    while True:
        try:
            line = input('sportrun' + _ctx())
        except EOFError:
            print('\n再见。')
            return 0
        except KeyboardInterrupt:
            print('\n（输入 help 查看命令，exit 退出）')
            continue
        line = line.strip()
        if not line:
            continue
        if line in ('exit', 'quit', 'q', '退出'):
            print('再见。')
            return 0
        if line in ('-help', '--help', '-h', 'help', '?', '帮助'):
            cli_help.print_help()
            continue
        if line in ('flows', 'stages', 'help flows', 'help stages'):
            cli_help.print_flows()
            continue
        if line in ('version', '-V', '--version'):
            cli_help.print_version()
            continue
        if line.startswith('help '):
            cli_help.print_command_help(line[5:].strip())
            continue
        if line in ('clear', 'cls'):
            os.system('cls' if os.name == 'nt' else 'clear')
            continue
        try:
            tokens = _split(line)
        except ValueError as e:
            print('命令格式错误: %s' % e)
            continue
        if not tokens:
            continue
        if tokens[0] in ('sportrun', 'sportrun.exe'):
            tokens = tokens[1:]
            if not tokens:
                print('已经在 SportRun 交互界面；直接输入 help 查看命令。')
                continue
        rc = 0
        try:
            rc = cli.dispatch(tokens, startup=False) or 0
        except KeyboardInterrupt:
            print('\n已中断当前命令。')
            rc = 130
        except SystemExit as e:
            rc = int(e.code or 0)
        except Exception as e:
            print('命令执行失败: %s' % e)
            rc = 1
        if rc not in (0, None):
            print('命令返回码: %s（输入 help 查看命令）' % rc)
        _hint(tokens, rc)


if __name__ == '__main__':
    sys.exit(main())
