#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI 命令模板与帮助渲染。

模板来源（2026-12 调研，均为热门 CLI 的官方文档/仓库）：
- ruff   https://docs.astral.sh/ruff/configuration/   Usage / Commands / Options + help 子命令
- uv     https://docs.astral.sh/uv/reference/cli/      uv [OPTIONS] <COMMAND> + uv help [COMMAND]
- cargo  https://doc.rust-lang.org/cargo/commands/cargo-help.html   cargo help [subcommand]
- git    https://git-scm.com/docs                      git help <cmd>、-h/--help
- gh     https://cli.github.com/manual/                0 成功 / 非 0 失败，子命令 + --help
- clig.dev https://clig.dev/                           帮助分区、示例、错误到 stderr、标准 flag
- Heroku CLI Style Guide https://devcenter.heroku.com/articles/cli-style-guide  小写命令、flag 优先、--json

本模块只做“帮助/模板/规范化”，不执行命令。
"""
from difflib import get_close_matches

from . import __version__
from .paths import ROOT

VERSION = __version__
BIN = 'sportrun'

COMMANDS = [
    # ---------------- 快速开始 ----------------
    {
        'name': 'init',
        'group': '快速开始',
        'summary': '首次配置向导（校区/配速/里程）',
        'usage': 'sportrun init [--campus 校区] [--pace 配速] [--km 里程] [--yes] [--install-tasks]',
        'subs': [],
        'options': [
            ('--campus 校区', '校区（wenxiang / shangchuan）'),
            ('--pace MM:SS', '配速，如 6:00'),
            ('--km 公里', '目标里程，如 1.52'),
            ('--yes', '全部使用默认值，不交互'),
            ('--install-tasks', '同时安装计划任务'),
        ],
        'examples': ['sportrun init', 'sportrun init --yes'],
        'compat': [],
        'related': ['detect', 'run'],
    },
    {
        'name': 'bootstrap',
        'group': '快速开始',
        'summary': '检查/重建运行环境（Node、WMPFDebugger、依赖、key、凭据）',
        'usage': 'sportrun bootstrap [check|run] [--skip-credentials]',
        'subs': [('check', '只检查现状，不下载/不修改'), ('run', '一键重建（默认）')],
        'options': [('--skip-credentials', '只重建 key/接口，不重新登录')],
        'examples': ['sportrun bootstrap check', 'sportrun bootstrap'],
        'compat': ['sportrun bootstrap --check'],
        'related': ['detect', 'creds', 'keys'],
    },
    {
        'name': 'creds',
        'group': '快速开始',
        'summary': '检测/切换当前微信凭据',
        'usage': 'sportrun creds [detect|sync] [--name 别名] [--mask]',
        'subs': [('detect', '只检测并打印，不写文件'), ('sync', '检测并同步到 config/数据库（默认）')],
        'options': [
            ('--name 别名', '同步时新账号别名'),
            ('--no-record', '只更新 config，不写 accounts.json'),
            ('--mask', '打码显示 openid/userid（默认完整）'),
        ],
        'examples': ['sportrun creds detect', 'sportrun creds sync', 'sportrun creds sync --mask'],
        'compat': ['sportrun creds --detect', 'sportrun creds --sync'],
        'related': ['db', 'account', 'multi'],
    },
    {
        'name': 'guide',
        'group': '快速开始',
        'summary': '查看完整使用引导',
        'usage': 'sportrun guide',
        'subs': [],
        'options': [],
        'examples': ['sportrun guide'],
        'compat': [],
        'related': ['init', 'flows', 'help'],
    },
    {
        'name': 'detect',
        'group': '快速开始',
        'summary': '只读检测环境/账号/数据库/接口等对象',
        'usage': 'sportrun detect [对象...] [--json] [--offline] [--strict]',
        'subs': [],
        'options': [
            ('对象...', 'config device keys creds state tasks audit db api debugger node privacy env（省略=全部，all=全部）'),
            ('--json', 'JSON 输出'),
            ('--offline', '不联网'),
            ('--strict', '警告也按失败处理'),
        ],
        'examples': ['sportrun detect', 'sportrun detect db', 'sportrun detect api --offline'],
        'compat': [],
        'related': ['repair', 'status', 'doctor'],
    },
    {
        'name': 'net',
        'group': '诊断与维护',
        'summary': '代理/网络自动测试（只读 getHome）',
        'usage': 'sportrun net test [--offline] [--no-baseline] [--json]',
        'subs': [('test', '执行自动测试')],
        'options': [
            ('--offline', '只检查配置和本地代理端口，不联网'),
            ('--no-baseline', '不查询直连出口，只检查代理出口'),
            ('--json', 'JSON 输出'),
        ],
        'examples': ['sportrun net test', 'sportrun net test --offline'],
        'compat': [],
        'related': ['detect', 'status'],
    },
    {
        'name': 'repair',
        'group': '快速开始',
        'summary': '修复可自动处理的问题',
        'usage': 'sportrun repair [对象...] [--yes] [--dry-run] [--force] [--json]',
        'subs': [],
        'options': [
            ('对象...', '同 detect；省略=全部，all=全部'),
            ('--yes', '允许有副作用的修复项'),
            ('--dry-run', '只显示计划，不修改'),
            ('--force', '强制修复（审计链等）'),
            ('--json', 'JSON 输出'),
        ],
        'examples': ['sportrun repair', 'sportrun repair --yes', 'sportrun repair db'],
        'compat': [],
        'related': ['detect', 'db'],
    },
    # ---------------- 跑步 ----------------
    {
        'name': 'run',
        'group': '跑步',
        'summary': '健康跑：检查时间窗 / 立即执行 / 等待窗口',
        'usage': 'sportrun run [check|start|auto] [--campus 校区] [--pace 配速] [--km 里程] [--dry-run] [--mask]',
        'subs': [
            ('check', '检查时间窗/学期/跑道（默认）'),
            ('start', '立即执行健康跑'),
            ('auto', '等待时间窗后自动执行（只做健康跑）'),
        ],
        'options': [
            ('--campus 校区', '校区（wenxiang / shangchuan）'),
            ('--pace MM:SS', '配速，如 6:00'),
            ('--km 公里', '目标里程'),
            ('--dry-run', '只打印计划，不执行'),
            ('--mask', '打码显示账号 openid/userid'),
        ],
        'examples': ['sportrun run check', 'sportrun run start', 'sportrun run auto --dry-run'],
        'compat': ['sportrun run --check', 'sportrun run --run', 'sportrun run --auto'],
        'related': ['auto', 'morning', 'verify'],
    },
    {
        'name': 'auto',
        'group': '跑步',
        'summary': '按当前时间自动选择晨跑/健康跑/等待窗口',
        'usage': 'sportrun auto [--dry-run] [--now] [--wait] [--mask]',
        'subs': [],
        'options': [
            ('--dry-run', '只打印计划'),
            ('--now', '不等待，立即尝试当前窗口'),
            ('--wait', '窗口还远也开始值守等待'),
            ('--mask', '打码显示账号 openid/userid'),
        ],
        'examples': ['sportrun auto --dry-run'],
        'compat': [],
        'related': ['run', 'status'],
    },
    {
        'name': 'morning',
        'group': '跑步',
        'summary': '晨跑值守（真实晨跑需本人现场刷卡）',
        'usage': 'sportrun morning [watch|test|now]',
        'subs': [
            ('watch', '值守：07:00 起轮询，需先刷卡（默认）'),
            ('test', '只读探测，不创建记录'),
            ('now', '立即尝试一次晨跑流程'),
        ],
        'options': [],
        'examples': ['sportrun morning watch', 'sportrun morning test'],
        'compat': ['sportrun morning --watch', 'sportrun morning --test', 'sportrun morning --now'],
        'related': ['run', 'status'],
    },
    {
        'name': 'multi',
        'group': '跑步',
        'summary': '多账号遍历执行跑步任务（每个账号等待手动切微信）',
        'usage': 'sportrun multi [run|plan] [--task 任务] [--accounts 账号] [--group 分组] [--dry-run] [--yes]',
        'subs': [('run', '实际执行（默认；逐账号等待手动切微信）'), ('plan', '预演计划，不执行（=--dry-run）')],
        'options': [
            ('--task health|morning', '任务类型（默认 health）'),
            ('--accounts all|别名,...', '账号选择（all=全部，或别名/openid 逗号分隔）'),
            ('--group 分组', '只遍历该逻辑分组的账号（openid 唯一身份）'),
            ('--campus 校区', '覆盖校区'),
            ('--pace 配速', '覆盖配速'),
            ('--km 里程', '覆盖里程'),
            ('--dry-run', '只打印计划'),
            ('--yes', '跳过批次确认（仍需手动切微信；不能跳过切换）'),
            ('--no-restore', '执行后不恢复原账号（默认恢复）'),
        ],
        'examples': ['sportrun multi plan --accounts all', 'sportrun multi run --accounts 别名1,别名2 --yes'],
        'compat': ['sportrun multi --task health --accounts all --dry-run'],
        'related': ['db', 'run', 'status'],
    },
    {
        'name': 'verify',
        'group': '跑步',
        'summary': '与服务端记录核对',
        'usage': 'sportrun verify [compare|baseline|watch]',
        'subs': [
            ('compare', '与最近基线对比（默认）'),
            ('baseline', '保存跑前基线'),
            ('watch 秒数', '轮询间隔，检测到有效次数变化即退出'),
        ],
        'options': [],
        'examples': ['sportrun verify compare', 'sportrun verify baseline', 'sportrun verify watch 60'],
        'compat': ['sportrun verify --compare', 'sportrun verify --baseline', 'sportrun verify --watch 60'],
        'related': ['status', 'db'],
    },
    # ---------------- 数据库与账号 ----------------
    {
        'name': 'db',
        'group': '数据库与账号',
        'summary': 'canonical 单库（账号/分组/反馈/备份）',
        'usage': 'sportrun db <子命令> [选项]',
        'subs': [
            ('init', '创建 canonical 数据库并显式导入旧配置'),
            ('info', '单库概览'),
            ('check', '一致性检查（默认不导入 legacy）'),
            ('verify', 'PRAGMA integrity_check'),
            ('reconcile', '分组/成员一致性对账（幂等）'),
            ('list', '列出 active canonical 账号'),
            ('show --account 别名', '账号详情/历史/服务端反馈'),
            ('set --account 别名 --field k=v', '修改账号字段/状态'),
            ('delete --account 别名', '删除账号（tombstone）'),
            ('delete --all --yes', '删除 canonical 数据库（备份后可恢复）'),
            ('backup [--out 文件]', '导出 JSON 备份（data/db-backups/）'),
            ('export --out 文件', '导出 canonical 数据库'),
            ('import-json --in 文件', '导入 canonical 数据库'),
            ('query --sql "SELECT ..."', '只读 SQL 查询'),
            ('active --account 别名', '切换当前账号'),
        ],
        'options': [
            ('--mask', 'list/show 打码显示 openid/userid（默认完整）'),
            ('--show-secret', '兼容旧参数（默认已完整，与 --mask 同给时以 --mask 为准）'),
        ],
        'examples': ['sportrun db info', 'sportrun db list --mask', 'sportrun db show --account 别名'],
        'compat': [],
        'related': ['account', 'multi', 'creds'],
    },
    {
        'name': 'group',
        'group': '数据库与账号',
        'summary': '账号分组管理（逻辑分组；openid 仍是唯一身份）',
        'usage': 'sportrun group <子命令> [选项]',
        'subs': [
            ('list', '列出分组'),
            ('show 分组', '查看分组及成员'),
            ('create 分组', '创建空分组'),
            ('delete 分组', '删除分组（只删成员关系，不删账号）'),
            ('add 账号 分组', '把账号加入分组'),
            ('remove 账号 分组', '把账号移出分组（不删账号）'),
            ('move 账号 --from A --to B', '移动账号所属分组'),
            ('import [all|分组] --to 分组', '导入账号成员关系（保留源分组）'),
        ],
        'options': [('--yes', 'delete 非交互确认')],
        'examples': ['sportrun group list', 'sportrun group create my-group',
                     'sportrun group import master --to my-group'],
        'compat': [],
        'related': ['account', 'db', 'multi'],
    },
    {
        'name': 'account',
        'group': '数据库与账号',
        'summary': 'canonical 账号生命周期/发现/切换（openid 主键）',
        'usage': 'sportrun account <子命令> [选项]',
        'subs': [
            ('show', '当前账号（默认完整 openid/userid）'),
            ('discover --group 分组', '从当前微信发现账号并注册到分组'),
            ('archive 名称', '归档账号（不删除历史）'),
            ('list [--group 分组]', 'canonical active 账号列表（--saved 查看旧镜像）'),
            ('set --openid ... --userid ...', '保存并切换账号'),
            ('use 名称', '切换到已保存账号'),
            ('import 文件', '从 JSON 导入账号'),
            ('delete 名称', '删除 canonical 账号（tombstone）'),
        ],
        'options': [('--mask', 'show/list 打码显示 openid/userid（默认完整）'),
                    ('--group 分组', 'list 时只列指定分组'),
                    ('--saved', 'list 时查看旧 accounts.json 镜像'),
                    ('--openid OPENID', 'show 时按 canonical openid/别名查询')],
        'examples': ['sportrun account show', 'sportrun account list --mask'],
        'compat': [],
        'related': ['db', 'creds'],
    },
    {
        'name': 'device',
        'group': '数据库与账号',
        'summary': '有限设备目录选项解析与只读 getHome 验证',
        'usage': 'sportrun device <resolve|list|show|use|catalog> [选项]',
        'subs': [
            ('resolve --account 别名', '进入选项树，逐级选择设备并验证'),
            ('list --account 别名', '列出账号已验证/已拒绝设备'),
            ('show --account 别名', '查看账号设备档案详情'),
            ('use --account 别名 <profile-id>', '切换账号内已验证的激活设备'),
            ('catalog list', '查看设备目录覆盖与来源'),
        ],
        'options': [
            ('--account 别名', 'resolve/list/show/use 的目标账号'),
            ('--non-interactive', 'resolve 时只返回下一步提示，不进入选项树'),
            ('--json', 'resolve 时输出 JSON'),
        ],
        'examples': ['sportrun device resolve --account my-acct', 'sportrun device catalog list'],
        'compat': [],
        'related': ['account', 'creds', 'api'],
    },
    {
        'name': 'tor',
        'group': '诊断与维护',
        'summary': '项目自有 Tor 严格转发、出口验证与生命周期',
        'usage': 'sportrun tor <provision|start|stop|verify|status|test> [--json]',
        'subs': [
            ('provision', '安装并校验 Tor Expert Bundle，创建 work/tor 配置并启动'),
            ('start', '启动项目 Tor，恢复并验证 SOCKS/Control 状态'),
            ('stop', '只停止项目 work/tor 下的 tor.exe'),
            ('verify', '建立新 circuit 并验证出口国家与出口哈希'),
            ('status', '查看 bootstrap、出口国家、验证期限和严格模式状态'),
            ('test', '经项目 Tor 做一次出口国家与 HTTP 连通性测试'),
        ],
        'options': [
            ('--bundle 文件', 'provision 时指定已核验 Expert Bundle'),
            ('--transport auto|direct|obfs4|webtunnel|snowflake', 'Tor 连接方式（默认 auto）'),
            ('--socks-port 端口', '项目 Tor SOCKS5 端口（默认 19050）'),
            ('--json', 'JSON 输出'),
        ],
        'examples': ['sportrun tor provision', 'sportrun tor verify', 'sportrun tor test --json'],
        'compat': [],
        'related': ['net', 'bootstrap', 'api'],
    },
    # ---------------- 诊断与维护 ----------------
    {
        'name': 'status',
        'group': '诊断与维护',
        'summary': '查看时间窗、账号、审计链、记录状态',
        'usage': 'sportrun status [--offline] [--mask]',
        'subs': [],
        'options': [
            ('--offline', '不联网'),
            ('--mask', '打码显示账号 openid/userid'),
        ],
        'examples': ['sportrun status', 'sportrun status --offline --mask'],
        'compat': [],
        'related': ['run', 'db', 'detect'],
    },
    {
        'name': 'doctor',
        'group': '诊断与维护',
        'summary': '兼容性体检（微信/WMPF/小程序更新后先跑）',
        'usage': 'sportrun doctor [--json]',
        'subs': [('check', '执行体检（默认）')],
        'options': [('--json', 'JSON 输出')],
        'examples': ['sportrun doctor'],
        'compat': [],
        'related': ['detect', 'repair'],
    },
    {
        'name': 'api',
        'group': '诊断与维护',
        'summary': '接口自检/注册表/调用工具',
        'usage': 'sportrun api [smoke|registry|invoke|call] [选项]',
        'subs': [
            ('smoke', '只读接口自检'),
            ('registry', '查看接口注册表'),
            ('invoke <名称>', '按注册表调用接口，如 getHome'),
            ('call <路径>', '直接调用 /f/api/... 路径'),
        ],
        'options': [
            ('--config', '配置文件路径'),
            ('--params JSON', '接口参数（默认 {}）'),
            ('--sign-fields 字段', '签名参与字段'),
            ('--sign-key KEY', '签名 key'),
            ('--method POST|GET', 'HTTP 方法（默认 POST）'),
            ('--run-file 文件', '批量实验数据 JSON'),
            ('--no-redact', '输出不脱敏（默认脱敏）'),
        ],
        'examples': ['sportrun api smoke', 'sportrun api invoke getHome'],
        'compat': ['sportrun api --smoke'],
        'related': ['creds', 'keys'],
    },
    {
        'name': 'privacy',
        'group': '诊断与维护',
        'summary': '本机隐私痕迹检查/加固/清理',
        'usage': 'sportrun privacy [check|harden|scrub|clipboard] [--days 天数]',
        'subs': [
            ('check', '检查配置/日志/指纹一致性（默认）'),
            ('harden', '收紧 config/sportrun.json ACL'),
            ('scrub', '脱敏并清理 work/ 旧日志'),
            ('clipboard', '清空剪贴板'),
        ],
        'options': [('--days 天数', 'scrub 保留天数（默认 14）')],
        'examples': ['sportrun privacy check', 'sportrun privacy scrub --days 14'],
        'compat': ['sportrun privacy --check', 'sportrun privacy --scrub --days 14'],
        'related': ['opsec', 'detect'],
    },
    {
        'name': 'opsec',
        'group': '诊断与维护',
        'summary': '指纹一致性/审计链/痕迹清理',
        'usage': 'sportrun opsec [check|verify|purge|trace|egress] [选项]',
        'subs': [
            ('check', '配置指纹/审计链检查（默认）'),
            ('verify', '验证审计链（=--audit-verify）'),
            ('purge', '清理本机痕迹（危险，需 --yes 确认）'),
            ('trace', '查看服务端可见请求头'),
            ('egress', '出口/代理检查'),
        ],
        'options': [
            ('--all', 'purge 时删除整个 work/'),
            ('--remove-tasks', 'purge 时移除计划任务'),
            ('--json', 'JSON 输出'),
        ],
        'examples': ['sportrun opsec check', 'sportrun opsec verify', 'sportrun opsec purge --yes'],
        'compat': ['sportrun opsec --check', 'sportrun opsec --audit-verify', 'sportrun opsec --purge'],
        'related': ['privacy', 'detect'],
    },
    {
        'name': 'keys',
        'group': '诊断与维护',
        'summary': '从小程序缓存重新提取签名 key',
        'usage': 'sportrun keys [extract]',
        'subs': [('extract', '提取并更新 config（默认）')],
        'options': [],
        'examples': ['sportrun keys', 'sportrun keys extract'],
        'compat': [],
        'related': ['detect', 'bootstrap'],
    },
    {
        'name': 'trace',
        'group': '诊断与维护',
        'summary': '输出服务端可见指纹/追踪信息（调试）',
        'usage': 'sportrun trace',
        'subs': [],
        'options': [],
        'examples': ['sportrun trace'],
        'compat': ['sportrun opsec trace'],
        'related': ['opsec', 'privacy'],
    },
    # ---------------- 帮助 ----------------
    {
        'name': 'help',
        'group': '帮助',
        'summary': '显示命令列表或某个命令的详细帮助',
        'usage': 'sportrun help [命令]',
        'subs': [],
        'options': [],
        'examples': ['sportrun help', 'sportrun help db', 'sportrun db --help'],
        'compat': ['sportrun -help', 'sportrun -h', 'sportrun --help'],
        'related': ['flows', 'version'],
    },
    {
        'name': 'flows',
        'group': '帮助',
        'summary': '查看跨阶段操作流程（首次/重建/换号/多账号/迁移）',
        'usage': 'sportrun flows',
        'subs': [],
        'options': [],
        'examples': ['sportrun flows'],
        'compat': ['sportrun stages'],
        'related': ['help'],
    },
    {
        'name': 'version',
        'group': '帮助',
        'summary': '显示版本信息',
        'usage': 'sportrun version',
        'subs': [],
        'options': [],
        'examples': ['sportrun version', 'sportrun --version'],
        'compat': ['sportrun -V'],
        'related': ['help'],
    },
]

COMMAND_NAMES = [c['name'] for c in COMMANDS]
GROUP_ORDER = ['快速开始', '跑步', '数据库与账号', '诊断与维护', '帮助']

# 兼容旧别名（命令级）
LEGACY_COMMANDS = {
    'trace': ['opsec', '--trace'],
    'stages': ['flows'],
    'credentials': ['creds'],
    'database': ['db'],
}

# 新的规范子命令 -> 旧 flag（兼容层；None 表示无需附加 flag）
SUBCOMMANDS = {
    'run': {'check': '--check', 'start': '--run', 'run': '--run', 'auto': '--auto'},
    'morning': {'watch': '--watch', 'test': '--test', 'now': '--now'},
    'verify': {'compare': '--compare', 'baseline': '--baseline'},
    'privacy': {'check': '--check', 'harden': '--harden', 'scrub': '--scrub', 'clipboard': '--clipboard'},
    'opsec': {'check': '--check', 'verify': '--audit-verify', 'audit-verify': '--audit-verify',
              'purge': '--purge', 'trace': '--trace', 'egress': '--egress'},
    'api': {'smoke': '--smoke', 'registry': '--registry'},
    'bootstrap': {'check': '--check', 'run': None},
    'creds': {'detect': '--detect', 'sync': '--sync'},
    'keys': {'extract': None},
    'doctor': {'check': None},
    'multi': {'run': None, 'plan': '--dry-run'},
    'detect': {'all': None},
    'repair': {'all': '--all'},
}

# 常见短选项（仅映射到实际支持该 long option 的命令）
SHORT_OPTIONS = {'-y': '--yes', '-q': '--quiet'}
SHORT_SUPPORT = {
    '-y': {'repair', 'detect', 'multi', 'auto', 'init'},
    '-q': {'repair', 'detect'},
}

# 互斥模式（按热门 CLI 的“子命令/Mode 只能选一个”约定）
MODE_GROUPS = {
    'run': ('--check', '--run', '--auto'),
    'morning': ('--watch', '--test', '--now'),
    'verify': ('--baseline', '--compare'),
    'api': ('--smoke', '--registry', '--invoke', '--call', '--run-file'),
}

# 需要带值的子命令
SUBCOMMAND_VALUES = {
    'api': {'invoke': '--invoke', 'call': '--call'},
    'verify': {'watch': '--watch'},
}


class CliUsageError(Exception):
    """CLI 用法错误（返回码 2）。"""


def _display_name(name):
    raw = str(name or '').strip().lower()
    if raw.startswith('sportrun'):
        raw = ' '.join(raw.split()[1:])
    return raw


def command_spec(name):
    key = _display_name(name).split()[0] if _display_name(name) else ''
    for cmd in COMMANDS:
        if cmd['name'] == key:
            return cmd
    return None


def suggest(name):
    key = _display_name(name)
    if not key:
        return ''
    matches = get_close_matches(key, COMMAND_NAMES, n=1, cutoff=0.7)
    return matches[0] if matches else ''


def expand_legacy(argv):
    """命令级别旧别名展开（trace -> opsec trace 等）。"""
    argv = list(argv)
    if not argv:
        return argv
    first = argv[0].lower()
    if first in LEGACY_COMMANDS:
        return LEGACY_COMMANDS[first] + argv[1:]
    return argv


def normalize_argv(argv):
    """把规范化子命令写法转换为既有实现参数（旧写法保持不变）。"""
    argv = list(argv)
    if not argv:
        return argv
    cmd = argv[0]
    rest = argv[1:]
    if not rest:
        return argv
    sub = rest[0]
    if not sub.startswith('-'):
        if cmd in SUBCOMMANDS and sub in SUBCOMMANDS[cmd]:
            flag = SUBCOMMANDS[cmd][sub]
            rest = ([] if flag is None else [flag]) + rest[1:]
        elif cmd in SUBCOMMAND_VALUES and sub in SUBCOMMAND_VALUES[cmd]:
            if len(rest) < 2:
                raise CliUsageError('%s %s 需要一个值' % (cmd, sub))
            rest = [SUBCOMMAND_VALUES[cmd][sub], rest[1]] + rest[2:]
    # 互斥模式校验（run --check --run 等应报用法错误，而不是静默取第一个）
    group = MODE_GROUPS.get(cmd)
    if group:
        selected = [flag for flag in group if flag in rest]
        if len(selected) > 1:
            raise CliUsageError('%s 的模式只能选一个: %s' % (cmd, ' / '.join(f.replace('--', '') for f in selected)))
    # 短选项归一化（-- 之后不处理）
    converted = []
    for i, tok in enumerate(rest):
        if tok == '--':
            # \`--\` 终止选项解析，但后续参数必须保留给模块 parser
            converted.extend(rest[i:])
            break
        if tok in SHORT_OPTIONS and cmd in SHORT_SUPPORT.get(tok, set()):
            converted.append(SHORT_OPTIONS[tok])
        else:
            converted.append(tok)
    return [cmd] + converted


def _command_line(spec):
    return '  %-14s %s' % (spec['name'], spec['summary'])


def print_version(stream=None, detail=False):
    import platform
    import sys
    stream = stream or sys.stdout
    print('%s %s' % (BIN, VERSION), file=stream)
    if detail:
        print('Python %s (%s)' % (platform.python_version(), sys.platform), file=stream)
        print('程序目录: %s' % ROOT, file=stream)


def print_help(stream=None):
    import sys
    stream = stream or sys.stdout
    print('SportRun %s  —  微信小程序安全测试与自动化工具链' % VERSION, file=stream)
    print('', file=stream)
    print('用法:', file=stream)
    print('  %s                      启动交互界面（之后命令不再写 %s 前缀）' % (BIN, BIN), file=stream)
    print('  %s <命令> [选项]          一次性执行' % BIN, file=stream)
    print('  %s help [命令]            查看帮助（等价 <命令> --help）' % BIN, file=stream)
    print('', file=stream)
    print('命令:', file=stream)
    for group in GROUP_ORDER:
        rows = [c for c in COMMANDS if c['group'] == group]
        if not rows:
            continue
        print('  [%s]' % group, file=stream)
        for spec in rows:
            print(_command_line(spec), file=stream)
    print('', file=stream)
    print('选项:', file=stream)
    print('  -h, --help            显示帮助（可加在任意命令后，如 %s db --help）' % BIN, file=stream)
    print('  -V, --version         显示版本', file=stream)
    print('  -y, --yes             跳过确认（repair/multi/auto 等）', file=stream)
    print('  -q, --quiet           减少非必要输出（repair/detect）', file=stream)
    print('  --mask                打码显示账号 openid/userid（部分命令，默认完整）', file=stream)
    print('', file=stream)
    print('示例:', file=stream)
    for line in ('sportrun init', 'sportrun detect', 'sportrun run check',
                 'sportrun db list --mask', 'sportrun help db'):
        print('  %s' % line, file=stream)
    print('', file=stream)
    print('退出码: 0 成功 | 1 运行失败 | 2 用法/参数错误 | 3 命令加载失败 | 4 锁占用 | 130 已中断', file=stream)
    print('环境变量: SPORTRUN_DB_DIR（数据库目录） | SPORTRUN_ROOT（程序根目录） | PYTHONUTF8=1（管道/重定向 UTF-8）', file=stream)
    print('交互界面: 输入 -help 显示本帮助，help <命令> 查看详情，flows 查看流程，exit 退出。', file=stream)
    print('更多帮助: %s help <命令>    文档: docs/README.md' % BIN, file=stream)


def print_command_help(name, stream=None):
    import sys
    stream = stream or sys.stdout
    raw = _display_name(name)
    if raw in LEGACY_COMMANDS:
        raw = LEGACY_COMMANDS[raw][0]
    if raw == 'shell':
        print_help(stream)
        return 0
    parts = raw.split()
    if len(parts) > 1 and parts[0] in COMMAND_NAMES:
        rc = print_command_help(parts[0], stream)
        print('', file=stream)
        print('子命令详细参数请运行: %s %s --help' % (BIN, raw), file=stream)
        return rc
    spec = command_spec(raw)
    if spec is None:
        print('错误: 没有找到命令 "%s"' % (name or ''), file=sys.stderr)
        hint = suggest(name)
        if hint:
            print('你是不是想运行: %s %s' % (BIN, hint), file=sys.stderr)
        print('输入 %s help 查看命令列表。' % BIN, file=sys.stderr)
        return 2
    print('%s %s  —  %s' % (BIN, spec['name'], spec['summary']), file=stream)
    print('', file=stream)
    print('用法:', file=stream)
    print('  %s' % spec['usage'], file=stream)
    if spec['subs']:
        print('', file=stream)
        print('子命令:', file=stream)
        for sub, desc in spec['subs']:
            print('  %-22s %s' % (sub, desc), file=stream)
    if spec['options']:
        print('', file=stream)
        print('选项:', file=stream)
        for opt, desc in spec['options']:
            print('  %-24s %s' % (opt, desc), file=stream)
    if spec['examples']:
        print('', file=stream)
        print('示例:', file=stream)
        for example in spec['examples']:
            print('  %s' % example, file=stream)
    if spec.get('compat'):
        print('', file=stream)
        print('兼容写法（旧参数仍可用）:', file=stream)
        for compat in spec['compat']:
            print('  %s' % compat, file=stream)
    if spec.get('related'):
        print('', file=stream)
        print('相关命令: %s' % ' / '.join(spec['related']), file=stream)
    print('', file=stream)
    print('输入 %s --help 查看全部命令；%s help <命令> 查看其他命令。' % (BIN, BIN), file=stream)
    return 0


FLOWS = [
    ('首次使用', ['init', 'detect', 'repair --yes', 'db init', 'creds sync', 'run check', 'run start']),
    ('环境重建', ['bootstrap check', 'bootstrap run', 'detect', 'repair --yes', 'detect']),
    ('日常全自动', ['auto']),
    ('日常健康跑', ['run check', 'run start', 'verify compare']),
    ('换微信账号', ['creds sync', 'db list', 'db active --account 别名', 'run check', 'run start']),
    ('多账号执行', ['db info', 'multi plan --accounts all', 'multi run --accounts all --yes', 'status', 'db show --account 别名']),
    ('迁移/备份', ['db export --out data/backup.json', 'db import-json --in data/backup.json', 'db check']),
    ('排错', ['status', 'detect', 'repair', 'detect', 'api smoke']),
    ('晨跑准备', ['run check', 'morning watch']),
]


def print_flows(stream=None):
    import sys
    stream = stream or sys.stdout
    print('跨阶段操作流程（跨阶段 workflow；命令已按规范子命令写法）', file=stream)
    for name, steps in FLOWS:
        print('  %s: %s' % (name, ' -> '.join(steps)), file=stream)
    print('说明: detect/repair 同时影响环境、账号、数据库；db 同时服务于迁移、换号和多人执行。', file=stream)
    print('旧参数写法（如 run --check、sportrun db list --mask 之外的历史 flag）仍兼容。', file=stream)
