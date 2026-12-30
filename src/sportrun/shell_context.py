"""Product-specific context, banner/prompt and interactive preflight providers."""
import sys

from . import errors


def interactive_preflight(startup_preflight):
    """Run the interactive-only startup check and pending device-setup prompt.

    ``startup_preflight(apply=True)`` is injected by the caller so this module
    does not import cli_runtime. Runs once before the banner when a session is
    entered without arguments and with ``startup=True``. Every failure is
    reduced to a safe message and never prevents the prompt from opening.
    """
    startup_preflight(apply=True)
    try:
        from . import db, device
        active = next((row for row in db.list_accounts('master') if row.get('active')), None)
        if not active or not device.is_device_setup_required(active) or not sys.stdin.isatty():
            return
        alias = active.get('alias') or active.get('openid') or active.get('userid') or ''
        if not alias:
            return
        try:
            from . import proxy_bridge
            proxy_bridge.begin_command()
            proxy_bridge.require_scope('device')
        except (Exception, SystemExit) as exc:
            print('[proxy] 当前账号要先通过本机端口门禁: %s' % errors.public_message(exc))
            print('[proxy] 请运行: sportrun proxy setup')
            return
        print('[device] 当前账号尚未完成设备选项解析，固定进入解析流程。')
        from . import device_cli
        try:
            device_cli.main(['resolve', '--account', alias])
        except (Exception, SystemExit) as exc:
            print('[device] 设备解析入口失败: %s' % errors.public_message(exc), file=sys.stderr)
    except (Exception, SystemExit) as exc:
        print('[device] 设备解析入口失败: %s' % errors.public_message(exc), file=sys.stderr)


def banner():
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


def context():
    try:
        from . import db
        rows = db.list_accounts('master')
        active = next((r for r in rows if r.get('active')), None)
        if active:
            return '[%s]> ' % (active.get('alias') or (active.get('openid') or '')[-6:])
    except Exception:
        pass
    return '> '
