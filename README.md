# SportRun Toolkit

> 微信小程序 **SportRun（思博特）** 授权环境安全测试与自动化工具链

![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

接口注册与签名复现 · 健康跑/晨跑自动化 · 账号数据库 · 环境自检与一键重建

## 简介

本项目用于**本人账号 / 已获得授权的测试环境**：复现微信小程序 SportRun 的客户端接口，提供跑步数据自动化、账号与数据库管理、本机环境诊断、隐私痕迹与审计链工具。

仅限学习、授权测试与自有账号使用；不得用于读取他人数据、代跑或破坏服务。

## 功能

- **交互式 CLI**：启动 `sportrun` 进入命令界面，之后无需重复输入前缀；内置 `help` 命令列表与跨阶段流程引导，命令结构参考 ruff/uv/cargo/git 的官方帮助模板。
- **跑步自动化**：健康跑按时间窗执行；晨跑值守需本人现场刷校园卡，程序不能伪造。
- **账号数据库（单库）**：data/db/master.sqlite3 为唯一 canonical 数据库，逻辑分组在同一库内，支持账号/分组/反馈/备份/校验。
- **多账号执行**：自动检测或指定账号，逐账号执行；程序会校验当前 PC 微信身份，拒绝跨账号错配。
- **环境自检/重建**：`detect` / `repair` 统一检测与修复，`bootstrap` 补齐运行环境。
- **隐私与安全**：配置权限收紧、日志脱敏、设备指纹一致性、审计链校验。

## 命令行结构

命令模板参考主流 CLI（ruff / uv / cargo / git 的 `用法 / 命令 / 选项 / 退出码` 结构），规范写法与旧参数兼容：

```text
sportrun                        启动交互界面（交互内命令不需要前缀）
sportrun <命令> [子命令] [选项]  一次性执行
sportrun help [命令]            查看帮助（等价 <命令> --help）
sportrun --version              查看版本（-V 只打版本号）
```

规范子命令示例：`run check`、`morning watch`、`bootstrap check`、`multi plan --accounts all`。旧写法（`run --check` 等）继续兼容，完整命令、旧写法对照、退出码、模板来源与版本对齐见 [CLI 参考](docs/CLI.md)。

## 安装

### 绿色版（推荐）

1. 从 [Releases](https://github.com/CwWwWwW/sportrun-toolkit/releases/latest) 下载最新 Windows 包；
2. 解压到**可写目录**（如 `D:\sportrun`，不要放 `Program Files`）；
3. 双击 `sportrun.exe` 或 `sportrun.cmd`，进入交互界面。

### 源码版

```powershell
git clone https://github.com/CwWwWwW/sportrun-toolkit.git
cd sportrun-toolkit
install.cmd
```

要求 Windows 10/11、Python 3.10+。完整环境步骤见 [文档索引](docs/README.md)。

## 快速开始

```powershell
sportrun
```

进入交互界面后，直接输入命令（**不需要再写 sportrun**）：

```text
detect                 检测环境；有失败项运行 repair
auto                   按当前时间自动选择晨跑/健康跑/等待窗口
repair --yes           修复可自动处理的问题
db init                首次创建账号主库并迁移旧数据
creds sync             检测当前微信并录入/切换账号
run check              检查跑步时间窗
run start              立即执行健康跑
help                   查看命令列表（help <命令> 看详情）
flows                  查看首次使用/重建/换号/多账号/迁移流程
exit                   退出
```

也可以一次性执行：`sportrun db info`、`sportrun detect`、`sportrun run check`。

## 常用命令

| 场景 | 命令（交互界面内） |
|---|---|
| 环境诊断 / 修复 | `detect` / `repair --yes` |
| 账号数据库 | `db info` / `db list` / `db show --account 别名`（默认完整，加 `--mask` 打码） |
| 分组与迁移 | `group list/create/add/move` / `db backup` / `db export` / `db import-json` |
| 多账号跑步 | `multi plan --accounts all` / `multi run --accounts all --yes` |
| 全自动 / 状态 | `auto` / `status` / `verify compare` |

账号信息默认完整显示（openid/userid）；`db list` / `db show` / `account list/show` / `creds` / `status` / `run check` 可加 `--mask` 打码（`--show-secret` 仅兼容旧用法）。日志与审计仍自动脱敏。完整命令、数据库字段、排障与接口说明见 [文档索引](docs/README.md)，命令模板与旧写法对照见 [CLI 参考](docs/CLI.md)。

## 使用前提与限制

- 仅限本人账号或已授权测试环境，风险自负；
- 跨账号跑步需要人工把 PC 微信切到目标账号，程序会逐账号等待切换；程序无法自动切换微信登录；
- 多账号遍历只在运行失败/用户手动跳过时跳过，不会因本地“今日已完成”记录自行取消；重复由服务端反馈判断；
- 晨跑需要本人在 07:00-07:45 到现场刷校园卡，软件不能伪造刷卡；
- 健康跑同一时段通常仅一次有效，服务端时间窗以程序检测结果为准；
- 服务端反作弊不保证 100% 通过；虚拟定位/代跑违反学校规定。

## 开发

```powershell
python -m pip install -e ".[dev,tools]"
pytest
ruff check src tests
```

## 安全与许可

- 本仓库为私密仓库，含测试账号凭据与客户端签名 key，请勿公开；安全问题见 [SECURITY.md](SECURITY.md)。
- MIT License，详见 [LICENSE](LICENSE)；第三方组件见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 账号与分组（v0.5+）

- canonical 账号身份以 `openid` 为主键；`userid` 只是账号字段。
- `sportrun account discover` 从当前微信读取账号并注册到主库/分组。
- `sportrun group ...` 管理逻辑分组；一个账号可属于多个分组，移动不会删除其它成员关系。
- 单库架构已移除物理分库命令；账号用 `account ...`，分组用 `group ...`，`multi --group` 只执行组内 active 账号。
- 本地历史跑步记录只作诊断，不作为跳过执行的依据；跳过只来自实际运行失败、用户手动跳过或服务端反馈。

- 账号/分组/任务状态架构：[docs/ACCOUNT_ARCHITECTURE.md](docs/ACCOUNT_ARCHITECTURE.md)
