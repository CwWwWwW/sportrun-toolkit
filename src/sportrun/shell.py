#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SportRun 交互式命令行。

启动词：sportrun
进入后直接输入命令（不需要再写 sportrun 前缀），例如：
  db info
  detect
  run --check
  -help
"""
import os
import shlex
import sys


STAGES = [
    ('0. 首次使用 / 重建环境', [
        ('guide', '查看完整使用引导'),
        ('init', '首次配置向导（校区/配速/里程）'),
        ('bootstrap --check', '检查运行环境是否齐全'),
        ('bootstrap', '一键补齐环境/依赖/WMPFDebugger'),
        ('detect', '检测全部对象（环境、凭据、数据库、接口等）'),
        ('repair', '修复可自动处理的问题（有副作用项需 --yes）'),
    ]),
    ('1. 状态 / 诊断', [
        ('status', '查看时间窗、账号、审计链、记录状态（可加 --mask 打码）'),
        ('doctor', '兼容性体检（微信/WMPF/小程序更新后先跑）'),
        ('api --smoke', '只读接口自检'),
        ('privacy --check', '检查本机隐私痕迹/ACL'),
        ('opsec --check', '配置指纹、审计链检查'),
        ('detect config/keys/creds/db/api/...', '只检测指定对象'),
    ]),
    ('2. 账号 / 数据库', [
        ('db info', '主库+分库概览'),
        ('db list', '账号列表（默认完整 openid/userid；--mask 打码）'),
        ('db show --account 别名', '账号详情/状态/跑步记录（可加 --mask 打码）'),
        ('db init', '首次创建主库并迁移旧数据'),
        ('db set --account 别名 --field alias=新名', '修改一项或多项数据'),
        ('db create --name 新分库', '手动创建分库'),
        ('db rename --old 旧名 --new 新名', '重命名分库'),
        ('db transfer --account 别名 --from 源库 --to 目标库', '转移账号（可加 --field）'),
        ('db import --from master --to 目标库 --account 别名', '从主库/其他分库导入'),
        ('db export --out data/backup.json', '导出整套数据库（迁移/备份）'),
        ('db import-json --in data/backup.json', '导入整套数据库'),
        ('db query --db master --sql "SELECT ..."', '只读 SQL 查询'),
        ('db active --account 别名', '切换当前账号'),
        ('account list / show / set', '旧版账号列表/设置（默认完整；list/show 可加 --mask 打码）'),
        ('creds', '检测当前微信并录入/切换账号（可加 --mask 打码）'),
        ('multi --task health --accounts all --dry-run', '多账号遍历预演'),
    ]),
    ('3. 跑步', [
        ('run --check', '检查时间窗/学期/跑道（可加 --mask 打码）'),
        ('run --run', '立即执行健康跑'),
        ('auto', '按当前时间自动选择晨跑/健康跑/等待窗口'),
        ('run --auto', '健康跑等待窗口模式（只做健康跑）'),
        ('multi --task health --accounts 别名 --yes', '多账号集中执行'),
        ('morning --watch', '晨跑值守（需现场刷卡）'),
        ('verify --compare', '核对服务端记录'),
    ]),
    ('4. 维护 / 安全 / 清理', [
        ('db check', '一致性检查并修复主库汇总'),
        ('db export --out data/backup.json', '迁移前先备份'),
        ('privacy --harden', '收紧配置/账号文件权限'),
        ('privacy --scrub --days 14', '脱敏并清理旧日志'),
        ('opsec --audit-verify', '验证审计链'),
        ('opsec --purge', '清理本机痕迹（危险，确认后执行）'),
    ]),
    ('5. 帮助 / 退出', [
        ('-help', '显示本菜单'),
        ('help db', '查看某个命令的详细用法'),
        ('help run / help multi / help detect', '按主题查看'),
        ('flows', '查看跨阶段操作流程（首次/重建/换号/多账号/迁移）'),
        ('exit / quit', '退出交互界面'),
    ]),
]

COMMANDS = {
    'guide': ('入门引导', '查看完整使用流程', ['init', 'status', 'detect']),
    'init': ('首次配置', '配置校区/配速/里程等基础项', ['detect', 'run --check']),
    'bootstrap': ('环境重建', '检查/补齐 Node、WMPFDebugger、依赖、key 等', ['detect', 'repair', 'creds']),
    'detect': ('检测', '只读检查全部或指定对象；不会修复', ['repair', 'status', 'db check']),
    'repair': ('修复', '修复可自动处理对象；有副作用动作加 --yes', ['detect', 'db check']),
    'status': ('状态', '时间窗、账号、审计、今日记录', ['run --check', 'db info']),
    'doctor': ('兼容性体检', '微信/WMPF/小程序更新后先跑', ['detect', 'repair']),
    'api': ('接口', '只读接口自检/调用', ['creds', 'keys']),
    'creds': ('微信凭据', '检测当前微信并录入/切换到数据库', ['db info', 'multi --dry-run']),
    'keys': ('签名 key', '从小程序缓存重新提取 key', ['detect', 'bootstrap']),
    'account': ('账号', '旧版账号管理；数据库会自动同步', ['db list', 'db active', 'creds']),
    'db': ('账号数据库', '主库+分库：增删改查、转移、导入导出、查询', ['multi', 'account', 'db check']),
    'multi': ('多账号跑步', '自动检测/选择单个/多个/全部账号遍历执行', ['db list', 'db show', 'status']),
    'run': ('跑步', '健康跑检查/立即执行/自动模式', ['db show', 'status', 'verify']),
    'morning': ('晨跑', '晨跑值守/测试；真实晨跑需现场刷卡', ['run --check', 'status']),
    'verify': ('核对', '与服务端记录核对', ['db show', 'status']),
    'privacy': ('隐私', '检查/收紧/清理本机痕迹', ['detect', 'opsec']),
    'opsec': ('安全', '指纹、审计链、清理与追踪', ['detect', 'privacy']),
    'auto': ('自动流程', '按当前时间自动决定健康跑/晨跑等待', ['status', 'run --auto']),
}

NEXT_HINTS = {
    'detect': '下一步：有失败项运行 repair；没有失败项可 status 或 db info。',
    'repair': '下一步：再运行 detect 复核；数据库问题可 db check。',
    'bootstrap': '下一步：detect 复核环境；缺凭据运行 creds。',
    'creds': '下一步：db info 确认账号；multi --dry-run 预演多账号。',
    'db init': '下一步：db info / db list 查看账号；需要时 db create 建分库。',
    'db create': '下一步：db import 从主库/其他分库导入账号，或 db transfer 转移账号。',
    'db import': '导入后可直接 multi 遍历；建议先 multi --dry-run 预演。',
    'db transfer': '下一步：db list / db show 核对目标分库；db check 做一致性检查。',
    'db export': '下一步：保存好 JSON；迁移到新机器用 db import-json。',
    'db check': '下一步：db info / detect db 复核；有警告按提示处理。',
    'db active': '下一步：status / run --check；运行前确认微信已登录且小程序已打开。',
    'account': '下一步：db list 核对数据库；creds 检测当前微信是否一致。',
    'run --check': '下一步：窗口内运行 run --run；或 run --auto 让程序等待窗口。',
    'run --run': '下一步：verify --compare 核对服务端；db show 查看落库。',
    'run --auto': '后台模式可按当前时间自动执行；退出后可用 status 查看。',
    'multi': '下一步：status / db show 核对结果；真实跨账号需人工切微信。',
    'morning': '下一步：未刷卡会跳过；刷卡后重试 morning --watch。',
    'verify': '下一步：db show 与 status 交叉核对。',
    'privacy': '下一步：privacy --harden；opsec --audit-verify。',
    'opsec': '下一步：需要彻底清理时 opsec --purge（危险，先确认）。',
}



FLOWS = [
    ('首次使用', ['detect', 'repair', 'db init', 'creds', 'run --check', 'run --run']),
    ('环境重建', ['bootstrap --check', 'bootstrap', 'detect', 'repair --yes', 'detect']),
    ('日常全自动', ['auto']),
    ('日常健康跑', ['run --check', 'run --run', 'verify --compare']),
    ('换微信账号', ['creds', 'db list', 'db active --account 别名', 'run --check', 'run --run']),
    ('多账号执行', ['db info', 'multi --dry-run', 'multi --yes', 'status', 'db show --account 别名']),
    ('迁移/备份', ['db export --out data/backup.json', 'db import-json --in data/backup.json', 'db check']),
    ('排错', ['status', 'detect', 'repair', 'detect', 'api --smoke']),
    ('晨跑准备', ['run --check', 'morning --watch']),
]


def print_flows(stream=None):
    stream = stream or sys.stdout
    print('跨阶段操作流程（命令不带 sportrun 前缀）', file=stream)
    for name, steps in FLOWS:
        print('  %s: %s' % (name, ' -> '.join(steps)), file=stream)
    print('说明：detect/repair 同时影响环境、账号、数据库；db 同时服务于迁移、换号和多人执行。', file=stream)


def print_menu(stream=None):
    _print_menu(stream)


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


def _print_menu(stream=None):
    stream = stream or sys.stdout
    print('=' * 72, file=stream)
    print('SportRun CLI 命令菜单（进入界面后命令不需要 sportrun 前缀）', file=stream)
    print('外部一次性执行：sportrun <命令>；例如 sportrun db info', file=stream)
    print('=' * 72, file=stream)
    for title, rows in STAGES:
        print('\n[%s]' % title, file=stream)
        for command, desc in rows:
            print('  %s  —  %s' % (command, desc), file=stream)
    print('\n推荐顺序：detect -> repair -> db init -> creds -> run --check -> run --run', file=stream)
    print('跨阶段说明：detect/repair 同时影响环境、账号、数据库；db 命令影响账号切换和多账号执行。', file=stream)
    print('输入 help <命令> 查看详情，例如 help db / help run；输入 flows 查看跨阶段流程；输入 exit 退出。', file=stream)


NEXT_HINTS.update({
    'auto': '下一步：自动模式会按时间窗执行/等待；退出后可用 status 查看。',
    'flows': '流程包含多个阶段；可逐条执行，也可按推荐顺序复制命令。',
    'db info': '下一步：db list 查看账号，db subdbs 查看分库；迁移前先 db export。',
    'db list': '下一步：db show --account 别名 看详情；db active 切换；multi --dry-run 预演。',
    'db show': '下一步：db set 修改字段；db active 切号；multi --dry-run 预演。',
    'db subdbs': '下一步：db create 新建分库；db transfer/import 转移账号。',
    'db set': '下一步：db show 复查；db check 一致性检查。',
    'db query': '下一步：db export 备份；修改用 db set（query 只读）。',
    'status': '下一步：run --check 看跑步窗口；db info 看账号；detect 体检。',
    'api': '下一步：api --smoke 全量自检；失败先 detect/repair。',
    'doctor': '下一步：有异常运行 detect 定位，再 repair。',
    'privacy': '下一步：privacy --harden 收紧权限；opsec --audit-verify 验证审计。',
    'opsec': '下一步：需要彻底清理用 opsec --purge（危险）；审计断链用 repair audit --force。',
    'keys': '下一步：detect keys 复核；仍缺则 bootstrap。',
    'account': '下一步：db list 核对数据库；creds 同步当前微信。',
    'help': '输入 help <命令> 查看详情；输入 -help 返回分级菜单。',
});


def print_command_help(name, stream=None):
    return _print_command_help(name, stream)


def _print_command_help(name, stream=None):
    stream = stream or sys.stdout
    raw = name.strip().lower()
    aliases = {'credentials': 'creds', 'database': 'db'}
    if raw in COMMANDS:
        key = raw
    elif raw:
        key = aliases.get(raw.split()[0], raw.split()[0])
    else:
        key = ''
    if key in ('flows', 'stages'):
        print_flows(stream)
        return 0
    if key not in COMMANDS:
        print('没有找到命令帮助: %s' % name, file=stream)
        print('输入 -help 查看全部命令。', file=stream)
        return 1
    title, desc, related = COMMANDS[key]
    print('[%s] %s' % (title, key), file=stream)
    print('用途：%s' % desc, file=stream)
    if key == 'db':
        print('子命令：init/info/check/list/subdbs/show/create/rename/set/delete/', file=stream)
        print('        transfer/import/export/import-json/query/active', file=stream)
        print('示例：db info / db list / db show --account 别名 / db set --field alias=新名', file=stream)
        print('账号信息默认完整显示；db list / db show / account list / account show / creds / status / run --check', file=stream)
        print('均可加 --mask 打码（--show-secret 为兼容旧参数；它与 --mask 同时给出时以 --mask 为准）。', file=stream)
        print('跨阶段：db 同时服务于首次迁移、账号切换、多账号执行、备份迁移。', file=stream)
    if key == 'account':
        print('示例：account show / account show --mask / account list --mask', file=stream)
        print('账号信息默认完整显示；account list/show 可加 --mask 打码（set/use 回显完整）。', file=stream)
    if key in ('creds', 'status', 'run'):
        print('账号信息默认完整显示；可加 --mask 打码（如 creds --mask / status --mask / run --check --mask）。', file=stream)
    if key == 'run':
        print('示例：run --check / run --run / run --auto', file=stream)
    if key == 'multi':
        print('示例：multi --task health --accounts all --dry-run', file=stream)
        print('      multi --task health --accounts 别名 --yes', file=stream)
    if key == 'detect':
        print('示例：detect / detect config db / detect api', file=stream)
    if key == 'repair':
        print('示例：repair / repair config db / repair --yes', file=stream)
    print('相关命令：%s' % ' / '.join(related), file=stream)
    if key in NEXT_HINTS:
        hint = NEXT_HINTS[key]
        if hint.startswith('下一步：'):
            hint = hint[4:]
        print('下一步：%s' % hint, file=stream)
    print('输入 -help 返回菜单。', file=stream)
    return 0


def _hint(tokens, rc):
    if not tokens:
        return
    key = ' '.join(tokens)
    if key in NEXT_HINTS:
        print('提示：%s' % NEXT_HINTS[key])
        return
    if tokens[0] in NEXT_HINTS:
        print('提示：%s' % NEXT_HINTS[tokens[0]])


def _banner():
    print('=' * 72)
    print('SportRun CLI 交互界面')
    print('已进入启动词 sportrun；接下来直接输入命令，不需要再加 sportrun 前缀。')
    print('例如：detect / repair / db info / db list / run --check / multi --dry-run')
    print('推荐顺序：detect -> repair -> db init -> creds -> run --check -> run --run')
    print('输入 -help 查看分级命令菜单，help db 查看详细用法，flows 查看跨阶段流程，exit 退出。')
    try:
        from . import db
        snap = db.read_snapshot()
        if snap.get('exists'):
            print('数据库：%s 个分库 / %s 个账号 / %s 条跑步记录' % (
                snap.get('subdbs', 0), snap.get('accounts', 0), snap.get('runs', 0)))
        else:
            print('数据库：尚未创建；输入 db init 创建主库并迁移旧数据。')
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


def main(argv=None):
    from . import cli
    cli._prepare_io()
    if argv:
        # 兼容 sportrun shell 之后的参数：直接执行一次后退出
        return cli.dispatch(list(argv), startup=True)
    try:
        from . import db
        report = db.startup_check(apply=True)
        for warning in report.get('warnings') or []:
            print('[db] 启动检查警告: %s' % warning, file=sys.stderr)
    except Exception as e:
        print('[db] 启动检查失败（不影响命令）: %s' % e, file=sys.stderr)
    _banner()
    while True:
        try:
            line = input('sportrun' + _ctx())
        except EOFError:
            print('\n再见。')
            return 0
        except KeyboardInterrupt:
            print('\n（输入 exit 退出；输入 -help 查看命令）')
            continue
        line = line.strip()
        if not line:
            continue
        if line in ('exit', 'quit', 'q', '退出'):
            print('再见。')
            return 0
        if line in ('-help', '--help', 'help', '?', '-h'):
            _print_menu()
            continue
        if line in ('flows', 'help flows', 'help stages'):
            print_flows()
            continue
        if line.startswith('help '):
            parts = line[5:].strip().split()
            if parts and parts[0] in ('db', 'run', 'multi', 'detect', 'repair'):
                _print_command_help(parts[0])
            else:
                _print_command_help(line[5:].strip())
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
                print('已经在 SportRun 交互界面；直接输入命令，-help 查看菜单。')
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
            print('命令返回码: %s（输入 -help 查看命令，输入 help <命令> 查看用法）' % rc)
        _hint(tokens, rc)


if __name__ == '__main__':
    sys.exit(main())