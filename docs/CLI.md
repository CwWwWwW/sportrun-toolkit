# CLI 参考（命令模板）

> 版本：0.6.0（与 `pyproject.toml`、`src/sportrun/__init__.py`、`release_notes.md` 同步，由 `tools/check_version.py` 校验）
>
> 本页是命令的单一参考：命令结构参考热门 CLI（ruff / uv / cargo / git / gh）的官方帮助模板；规范子命令与旧参数写法并存，旧写法是兼容层。

## 1. 命令结构

```text
sportrun                        启动交互界面（进入后命令不再写 sportrun 前缀）
sportrun <命令> [子命令] [选项]  一次性执行
sportrun help [命令]            查看命令列表或命令详情
sportrun --version              查看版本
```

帮助层级（模仿 ruff/uv/git）：`sportrun --help` 列出命令（按组）；`sportrun help <命令>` 查看详情；`sportrun <命令> --help` 等价。帮助/版本是纯输出路径：不建库、不做启动检查、不 import 业务模块。未知命令 → stderr + 退出码 2，并给出“你是不是想运行”建议。

## 2. 命令分组与规范写法

| 组 | 命令 | 规范写法 | 旧写法兼容 |
|---|---|---|---|
| 快速开始 | `init` | `sportrun init` | — |
| 快速开始 | `bootstrap` | `sportrun bootstrap check` / `sportrun bootstrap run` | `bootstrap --check` |
| 快速开始 | `creds` | `sportrun creds detect` / `creds sync` | `creds --detect` / `--sync` |
| 快速开始 | `guide` | `sportrun guide` | — |
| 快速开始 | `detect` | `sportrun detect [对象...]` | `-detect` / `--detect` |
| 快速开始 | `repair` | `sportrun repair [对象...] [--yes]` | `-repair` |
| 跑步 | `run` | `sportrun run check\|start\|auto` | `run --check` / `--run` / `--auto` |
| 跑步 | `auto` | `sportrun auto` | — |
| 跑步 | `morning` | `sportrun morning watch\|test\|now` | `morning --watch` / `--test` / `--now` |
| 跑步 | `multi` | `sportrun multi plan\|run` | `multi --dry-run` / `--yes` |
| 跑步 | `verify` | `sportrun verify compare\|baseline\|watch 秒数` | `verify --compare` / `--baseline` / `--watch` |
| 数据库与账号 | `db` | `sportrun db init/info/check/verify/reconcile/backup/list/show/set/delete/export/import-json/query/active` | — |
| 数据库与账号 | `account` | `sportrun account show/list/discover/set/use/archive/delete`（`list --group`、`show --openid`） | — |
| 数据库与账号 | `group` | `sportrun group list/show/create/delete/add/remove/move/import` | — |
| 数据库与账号 | `device` | `sportrun device resolve\|list\|show\|use` / `device catalog list` | — |
| 诊断与维护 | `status` / `doctor` | `sportrun status` / `sportrun doctor` | — |
| 诊断与维护 | `tor` | `sportrun tor provision\|start\|stop\|verify\|status\|test` | — |
| 诊断与维护 | `api` | `sportrun api smoke\|registry\|invoke\|call` | `api --smoke` / `--registry` |
| 诊断与维护 | `privacy` | `sportrun privacy check\|harden\|scrub\|clipboard` | `privacy --check` / `--harden` / `--scrub` |
| 诊断与维护 | `opsec` | `sportrun opsec check\|verify\|purge\|trace\|egress` | `opsec --check` / `--audit-verify` / `--purge` |
| 诊断与维护 | `keys` | `sportrun keys extract` | `keys` |
| 帮助 | `help` / `flows` / `version` | `sportrun help [命令]` / `flows` / `version` | `-help` / `-h` / `stages` / `-V` |

`db list/show`、`account list/show`、`creds`、`status`、`auto`、`run check` 支持 `--mask` 打码（默认完整显示；日志/审计仍脱敏）。

设备字段只通过有限目录解析：

```text
sportrun device resolve --account <别名>
sportrun device list --account <别名>
sportrun device show --account <别名> [--profile-id <id>]
sportrun device use --account <别名> <profile-id>
sportrun device catalog list [--platform android|ios|ohos|diagnostic]
```

WMPF/`creds sync`、`account discover` 和其他新入库账号路径会设置 `device_setup_required=true`。交互终端进入固定选项树；非交互终端返回 `needs_device_resolution` 和下一步命令。解析完成前，业务命令被阻止。`account set` 不再接受 `--device-profile/--device-brand/--device-model/--device-ua`，也不存在自由品牌、型号、UA、HAR 导入或未知设备恢复入口。

选项树每一步只接受目录编号、分页、返回或退出。Android 在同一营销机型下显示地区/版本、精确 `Build.MODEL`、有界的 `BRAND候选` 和来源状态，实际候选不超过 4 个时额外提供“按目录顺序只读验证”；来源品牌只是验证假设，`000000` 才证明该原生组合有效。iOS 由硬件标识自动生成最多 4 个有序候选；HarmonyOS 只显示已验证原生字段，当前未验证数据不可选。已有档案时交互终端提供“复用现有档案”或“只读验证另一设备”；已有两个不同档案时在请求前警告，三类结果都保留该槽位警告。验证只调用 `getHome`：`000000` 保存并激活档案，`000017` 继续下一候选，`000016`、其他业务码、非 JSON、5xx 立即停止，网络异常最多重试一次。

项目自有 Tor 严格接口：

```text
sportrun tor provision [--bundle 文件] [--transport auto|direct|obfs4|webtunnel|snowflake] [--json]
sportrun tor start [--json]
sportrun tor verify [--json]
sportrun tor stop [--json]
sportrun tor status [--json]
sportrun tor test [--json]
```

`provision` 校验 Tor Expert Bundle SHA-256 `c1988c701de2f24f7d098d1d6d7f507b58f27740d097f29c246e0524d639b252`，安装到 gitignored `work/tor`，启动项目 SOCKS5 `127.0.0.1:19050` 与 Control `127.0.0.1:19051`。配置固定 `ExcludeExitNodes {cn},{hk},{mo},{tw}`；`verify` 经 SOCKS 实际读取出口国家，只接受非禁行地区，结果 30 分钟过期。配置哈希变化、bootstrap 未完成、control/circuit 不可用、端口停止或验证过期时，SportRun 请求直接阻断，不回退旧代理或直连。

## 3. 通用选项

| 选项 | 说明 |
|---|---|
| `-h, --help` | 显示帮助（可加在任意命令后；`help <命令>` 等价） |
| `-V, --version` | 显示版本；`-V` 只打版本号（可脚本解析），`--version` 追加 Python/运行目录 |
| `-y, --yes` | 跳过确认（repair/multi/auto 等） |
| `-q, --quiet` | 减少非必要输出（repair/detect） |
| `--mask` | 打码显示账号 openid/userid（部分命令；默认完整） |
| `--` | 终止选项解析，之后按位置参数处理（argparse 标准行为） |

约定：完整长选项 + 少量短选项；命令小写、flag kebab-case；错误写 stderr、结果/JSON 写 stdout；有副作用/联网命令建议显式模式或 `--dry-run`，脚本用 `--yes` 明确确认。短选项只保留 `-h/--help`、`-V/--version`、`-y/--yes`、`-q/--quiet`；`--dry-run` 不设短选项（uv/ripgrep/pipx 的 `-n` 语义各不相同，避免冲突）。`db query` / `api call` 的值以 `-` 开头时用 `--` 终止选项解析。

## 4. 退出码

| 码 | 含义 |
|---|---|
| 0 | 成功 |
| 1 | 运行/业务失败 |
| 2 | 用法/参数错误（argparse 与 `help 未知命令`） |
| 3 | 命令加载失败（依赖缺失等） |
| 4 | 已有批次/锁占用 |
| 130 | 被 Ctrl+C 中断（128+SIGINT） |

## 5. 每个 part 的模板来源

| 本项目 part | 参考的热门 CLI（一手来源） | 采用做法 |
|---|---|---|
| 顶层帮助/退出码/`--version` | ruff <https://docs.astral.sh/ruff/configuration/>、uv <https://docs.astral.sh/uv/reference/cli/>、git <https://git-scm.com/docs>、clig.dev <https://clig.dev/> | `用法/命令/选项/示例/退出码`；`-h/--help`、`-V/--version`；`help <cmd>`；成功 0、用法 2 |
| 命令分组 + `help` 子命令 | ruff（Usage/Commands/Options + `ruff help <command>`）、uv（`uv help [COMMAND]`）、cargo（`cargo help [subcommand]`） | 5 个功能组；`help <命令>` 与 `<命令> --help` 同源 |
| `bootstrap` / `creds` 动作拆分 | uv（`uv python install` 等动词子命令）、cargo | `bootstrap check\|run`、`creds detect\|sync` |
| `detect` / `repair` 目标参数 | ruff（`ruff check [FILES]` 位置参数）、cargo | `detect [对象...]`、`repair [对象...] [--yes]` |
| `run` / `auto` | docker（`docker <object> <verb>`，<https://docs.docker.com/reference/cli/docker/>）、cargo | `run check\|start\|auto`；`auto` 为顶层自动流程 |
| `morning` | Playwright CLI 动作子命令（<https://playwright.dev/python/docs/cli>）、uv | `morning watch\|test\|now` |
| `verify` | cargo/uv 子命令 | `verify compare\|baseline\|watch <秒>` |
| `multi` | uv/cargo 动作子命令 | `multi plan\|run` |
| `db` / `account` | uv pip / cargo 子命令组、gh auth（<https://cli.github.com/manual/>） | 资源域 = 真子命令；`db <sub>`、`account <sub>` |
| `status` / `doctor` | gh status、ruff 顶层命令 | 无参数主命令 + `--json` 等选项 |
| `api` | gh api（<https://cli.github.com/manual/gh_api>）、curl 风格 | `api smoke\|registry\|invoke\|call` |
| `privacy` / `opsec` | docker system prune、gh auth；clig.dev 危险操作确认 | 动作子命令 + `--yes`/`--dry-run` |
| `keys` | gh auth token、cargo | `keys extract`（默认） |
| 交互界面 | clig.dev（可交互/可脚本双模式） | 裸 `sportrun` 交互；所有命令均可加前缀一次性执行 |
| 错误/建议 | clig.dev（错误改写、建议修正、stderr）、argparse（<https://docs.python.org/3/library/argparse.html>）、clap（<https://docs.rs/clap/latest/clap/>） | 中文“错误/提示”+ stderr + 2；“你是不是想运行”建议 |
| 选项命名 | GNU Coding Standards（长选项/`--help`/`--version`，<https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html>）、POSIX Utility Conventions（`[]`/`\|`/`--`，<https://pubs.opengroup.org/onlinepubs/9699919799/basedefs/V1_chap12.html>） | 完整长选项、少量短选项、`--` 终止 |
| 输出约定 | Heroku CLI Style Guide（flag/描述/`--json`/stdout-stderr，<https://devcenter.heroku.com/articles/cli-style-guide>） | 结果 stdout、错误 stderr、`--json` 可脚本化 |

## 6. 版本对齐

- 版本真源：`src/sportrun/__init__.py` 的 `__version__`；
- `pyproject.toml` 的 `version`、`release_notes.md` 最新 `## SportRun Toolkit vX.Y.Z`、CLI `sportrun --version` 必须一致；
- 发布包目录/zip 名 `sportrun-win-x64-vX.Y.Z`；包内 `README.txt` 首行版本由 `tools/build_release.py` 写入；
- 校验：`python tools/check_version.py`（CI ubuntu/windows 两个 job 都执行）；构建脚本再次断言三处版本一致。

版本语义遵循 SemVer（<https://semver.org/>）；发布说明参考 Keep a Changelog（<https://keepachangelog.com/en/1.1.0/>）。

## 7. 兼容与弃用策略

- 旧参数（`run --check` 等）继续可用，帮助中列在“兼容写法”；
- `-help`、`?`、`stages`、`trace` 等历史入口保留为兼容别名；
- 未来弃用流程：文档标注 → stderr 弃用提示 ≥1 个版本 → 移除；
- 不再新增“模式 flag 隐式默认”的写法；新模式用子命令，并在本页与 `src/sportrun/cli_help.py` 同步登记。
