"""Pure interactive UI loop; execution is injected by the caller."""
import os
import shlex
import sys

from . import cli_help, errors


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


def split_line(line):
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


def hint(tokens, rc):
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


def _exit_code(exc):
    return errors.system_exit_code(exc)


def _call_executor(execute, tokens, startup):
    """Run one executor callback behind the shared exception boundary.

    One-shot ``argv`` and interactive-loop callers both use this helper so
    KeyboardInterrupt, SystemExit (including string/exception codes), unknown
    exceptions, and ``None`` results have identical exit-code semantics.
    Unknown exception messages are never echoed; only their type is shown.
    """
    try:
        rc = execute(tokens, startup=startup)
    except KeyboardInterrupt:
        print('\n已中断当前命令。')
        return errors.EXIT_INTERRUPT
    except SystemExit as exc:
        return _exit_code(exc)
    except errors.CommandError as exc:
        print('%s: %s' % (getattr(exc, 'code', 'error'), errors.public_message(exc)), file=sys.stderr)
        return exc.exit_code
    except Exception as exc:
        print('命令执行失败: %s' % errors.public_message(exc), file=sys.stderr)
        return errors.EXIT_FAIL
    return 0 if rc is None else rc


def run_session(argv=None, startup=True, execute=None, *, banner_fn=None,
                context_fn=None, split_fn=None, hint_fn=None):
    """Run once (argv) or the interactive loop; execute must be injected."""
    if execute is None:
        raise TypeError('execute callback is required')
    banner_fn = banner_fn or (lambda: None)
    context_fn = context_fn or (lambda: '> ')
    split_fn = split_fn or split_line
    hint_fn = hint_fn or hint
    if argv:
        return _call_executor(execute, list(argv), startup)
    banner_fn()
    while True:
        try:
            line = input('sportrun' + context_fn())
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
            tokens = split_fn(line)
        except ValueError as e:
            print('命令格式错误: %s' % e, file=sys.stderr)
            continue
        if not tokens:
            continue
        if tokens[0] in ('sportrun', 'sportrun.exe'):
            tokens = tokens[1:]
            if not tokens:
                print('已经在 SportRun 交互界面；直接输入 help 查看命令。')
                continue
        rc = 0
        rc = _call_executor(execute, tokens, False)
        if rc not in (0, None):
            print('命令返回码: %s（输入 help 查看命令）' % rc, file=sys.stderr)
        hint_fn(tokens, rc)
