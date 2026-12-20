# 架构说明（ARCHITECTURE）

当前重构范围、接口和验收依据见 [模块设计与验收矩阵](REFACTOR_DESIGN.md)、[接口清单](INTERFACE_INVENTORY.md) 和 [源码依赖清单](DEPENDENCY_INVENTORY.md)。重构新增的通用模块包括 `cli_parser`、`cli_runtime`、`shell_ui`、`shell_context`、`redaction`、`storage/`、`application/`；下文目录树保留原项目概览，具体变更状态以重构审查记录与当前源码为准。

## 目标

以「成熟项目」的方式组织 SportRun 安全测试/自动化工具链：可安装、可测试、可重建、可交接。

## 目录结构

    sportrun-toolkit/
    ├── README.md                    # 总览与快速开始
    ├── pyproject.toml               # 打包 / 依赖 / 工具配置（pip install -e）
    ├── requirements.txt
    ├── Makefile                     # setup / check / api / run / morning / verify / bootstrap / test / lint
    ├── LICENSE  SECURITY.md
    ├── .github/workflows/ci.yml     # CI：ruff + pytest（依赖安装联网，非发布门禁）
    ├── .editorconfig  .gitignore
    ├── src/sportrun/                # 核心包（pip 安装 / python -m sportrun.cli）
    │   ├── cli.py                   # 统一入口：交互式 shell + 一次性命令分发（argparse 中文错误/prog 规范化）
    │   ├── cli_help.py              # 命令注册表 + 帮助模板（参考 ruff/uv/cargo/git，见 docs/CLI.md）
    │   ├── shell.py                 # 交互界面：无前缀命令、help 菜单、flows 跨阶段引导
    │   ├── autoflow.py              # 一键自动：窗口判断/等待/向导/状态/引导
    │   ├── config.py                # 配置加载（config/ 下合并 example + 真实配置）
    │   ├── api.py                   # 83 接口注册表驱动客户端（签名/无签名/查询/上传）
    │   ├── runner.py                # 健康跑自动提交（时间窗/配速/打卡/stopRun）
    │   ├── morning.py               # 晨跑混合流程（用户刷卡 + 脚本代跑）
    │   ├── verify.py                # 跑前/跑后结果核对、轮询检测有效次数
    │   ├── privacy.py               # 本地痕迹最小化/日志脱敏/配置 ACL 加固
    │   ├── opsec.py                 # 指纹一致性/防篡改审计链/痕迹清理/可见指纹报告
    │   ├── doctor.py                # 兼容性体检（微信/WMPF/小程序/配置/任务）
    │   ├── bootstrap.py             # 一键重建（依赖/调试器/key/凭据/注册表）
    │   ├── keys.py                  # 从本机 wxapkg 中重新提取 datakey/linekey/schoolkey
    │   ├── credentials.py           # 通过 WMPFDebugger CDP 重新获取 openid/userid
    │   ├── device.py                # 设备档案优先级、严格校验与 setup 闸门
    │   ├── device_catalog.py        # 有限目录加载、选项层级与候选生成
    │   ├── device_profiles.py       # 账号级 verified/rejected 档案持久化
    │   ├── device_resolver.py       # 只读 getHome 状态机
    │   ├── device_cli.py            # device resolve/list/show/use/catalog
    │   ├── proxy_bridge.py          # 回环端口验证、出口指纹、租约和请求权限
    │   ├── proxy_cli.py             # proxy setup/test/status
    │   ├── device_catalog/          # 版本化 iOS/Android/OHOS/诊断目录与来源元数据
    │   ├── wxapkg.py                # V1MMWX 解密 / 解包 / 重打包工具
    │   └── srlib.py                 # wxapkg 解析/构建库
    ├── config/
    │   ├── sportrun.example.json    # 配置模板（无凭据）
    │   └── sportrun.json            # 本机真实配置（私密仓库内按项目要求提交）
    ├── data/
    │   ├── device_catalog/form_factor_overrides.json # 显式非手机品牌/型号校正表
    │   ├── data/api_endpoints.json       # 从小程序包静态提取的接口原始清单
    │   ├── api_spec_raw.json        # 每个接口的参数/签名原始推断
    │   ├── api_probe_result.json    # 只读接口实测结果
    │   └── data/sportrun_endpoints.json  # 最终接口注册表（签名 key/字段/默认参数/危险标记）
    ├── docs/
    │   ├── USAGE.md
    │   ├── README_方案说明.md
    │   ├── docs/README_一键重建.md
    │   ├── 接口清单.md
    │   ├── 安全测试报告.md
    │   ├── PRIVACY_AND_TRACES.md
    │   ├── OPSEC_MATRIX.md
    │   ├── ARCHITECTURE.md
    │   └── 实验数据模板.json
    ├── scripts/
    │   ├── run_health.cmd           # 健康跑计划任务入口（周一至五 09:05）
    │   ├── run_morning.cmd          # 晨跑值守入口（周二至五 06:58）
    │   └── install_tasks.ps1        # 注册/更新两个 Windows 计划任务
    ├── tools/                       # 逆向/分析脚本（非运行时依赖）
    │   ├── dump_endpoints.py  extract_api_spec.py  build_registry.py  gen_api_doc.py
    │   ├── flue_universal.py        # 从 flue.dll 生成 WMPFDebugger 偏移
    │   ├── cdp_wxlogin.js           # CDP 内执行 wx.login 取 code
    │   ├── ui.ps1                   # 简易 Windows UI 自动化（备用）
    │   └── analyze_*.py / probe_*.py / debug_*.py
    ├── tests/                       # pytest 单元测试（签名/注册表/wxapkg/配置）
    ├── work/                        # 运行时缓存（gitignored：WMPFDebugger、状态、日志）
    ├── app_src_v58/  app_src_module_run/   # 解包源码（gitignored，版权内容不提交）
    └── backup/                      # 原始小程序包备份（gitignored）

## 数据流

    PC 微信下载小程序包 (V1MMWX)
        └─ wxapkg.py 解密/解包 ──► app_src_*（本地）
              ├─ keys.py            ──► datakey/linekey/schoolkey ──► config/sportrun.json
              ├─ dump/extract/build ──► data/sportrun_endpoints.json（83 接口注册表）
              └─ WMPFDebugger + CDP ──► credentials.py ──► openid/userid ──► config/sportrun.json
                                                        │
                                                        └─ 新账号 setup_required ──► device resolve 选项树
                                                                                         │
                                                                      只读 getHome 000000 ──► verified profile
                                                        │
    api.py  ◄── config + registry ── 签名请求 ──► proxy_bridge/127.0.0.1 ──► 用户代理 ──► go.sportoa.com
        ├─ runner.py：getRunLine → startRun → runPunchCard×N → stopRun（1.5km 健康跑）
        ├─ morning.py：07:00 起尝试 startRun，检测刷卡放行后完成晨跑
        └─ verify.py：getHome/getPersonaldata 核对有效次数变化

## 模块职责

| 模块 | 职责 | 外部依赖 |
|---|---|---|
| cli.py | 统一入口，分发子命令 / 交互会话 | - |
| shell.py | 交互式 CLI、分级帮助、流程引导 | 标准库 |
| config.py | 配置合并/保存 | - |
| api.py | 注册表驱动调用、签名算法、smoke | requests |
| runner.py | 健康跑自动提交、状态文件、日志 | requests |
| morning.py | 晨跑值守、刷卡信号轮询、重试 | requests |
| verify.py | 结果核对/基线/轮询 | requests |
| privacy.py | 脱敏/日志轮转/ACL/剪贴板清理 | 标准库 |
| opsec.py | 设备指纹一致性校验、审计链、purge、trace 报告 | 标准库 |
| bootstrap.py | 环境重建、依赖下载、调试器启动 | requests/pip/npm/node |
| keys.py | wxapkg 缓存定位、key 重提取 | src/sportrun/srlib.py |
| credentials.py | CDP wx.login 换 openid/userid | node + WMPFDebugger + CDP |
| device_catalog.py / device_cli.py | 版本化有限目录、选项树、候选生成与账号档案命令 | 标准库 |
| device_resolver.py | 只读 getHome 顺序验证与 000000/000017/000016 状态机 | requests |
| device_profiles.py | 账号 extra 中 verified/rejected 档案、激活与 setup 状态 | db.py |
| proxy_bridge.py / proxy_cli.py | 固定回环端口，复核出口与 30 分钟租约，区分设备探测和业务权限 | requests |
| wxapkg.py / srlib.py | V1MMWX 解密/打包 | pycryptodome |

## 约定

- 运行产物分布在 work/、data/db、data/db-backups 与 config/（如 accounts.json）；data/、config/ 的示例/注册表按仓库规则提交，真实凭据/运行数据以私密仓库与 .gitignore/审查记录为准。
- 接口注册表是唯一事实来源：运行时只读 data/sportrun_endpoints.json。
- 小程序版本变化后按 README 的「一键重建」章节重新生成，不需要改代码。
- 测试设计为离线，但 CI 的依赖安装会联网，测试也无全局 socket/子进程阻断，不能宣称完全离线 CI；测试 job 不是发布门禁。
- 新账号设备字段只来自版本化目录选项；请求前必须通过账号 setup 闸门，验证只允许只读 `getHome`，不调用写接口。
- SportRun 请求只走用户指定的 `127.0.0.1:<端口>`；端口停止、出口变化、租约过期或服务验证失败时 fail closed。
## 分层与外部借鉴

| 层 | 模块 | 规则 | 借鉴 |
|---|---|---|---|
| 命令行入口 | `cli.py` / `shell.py` | 帮助/版本是纯输出；错误码统一；命令不带前缀 | ruff/uv 的 Usage/Commands、gh 的退出码约定 |
| 命令元数据 | `cli_help.py` | 帮助/子命令/文档由同一注册表渲染；注册表与模块映射做一致性测试 | ruff/uv 的 `help <command>` / `uv help [COMMAND]` |
| 任务内核 | `runner.py` / `morning.py` | 只负责一次跑步/晨跑执行；多账号不复制内核 | playwright/gh 的单命令职责 |
| 多账号循环 | `multirun.py` | 选账号 → 等待人工切微信 → 校验身份 → 调内核；不本地判重复 | `gh auth switch`、ansible serial/手动步骤 |
| 数据层 | `db.py` | 单个 canonical SQLite、逻辑分组、`backup_database` 的原子 JSON 导出、迁移/删除前的显式 SQLite 快照、显式 schema 迁移 | SQLite backup/VACUUM INTO 与成熟工具的数据迁移方式 |
| 错误/编码 | `errors.py` / `cli._prepare_io` | 0/1/2/3/4/130；Windows 按父控制台代码页选择输出编码 | PEP 528/540、argparse/clap 的用法错误约定 |
| 运维安全 | `privacy.py` / `opsec.py` | 日志/审计脱敏；配置 ACL；清理需确认 | 隐私最小化与审计链的常见做法 |

设计约束：

- `multirun` 是循环编排，不是第二套运行内核；账号重复只由服务端 `000005` 等失败反馈判断；
- 删除整个数据库前先生成经校验的 SQLite 快照，并把主库文件整体移到回收目录；移动失败回退，文件占用必须报错而不能静默成功；
- 帮助/版本/`flows` 不建库、不联网、不 import 业务模块；
- 程序只读写自身目录和用户显式指定的路径，不依赖任何外部代理/工作区的路径或权限。

## v0.5 账号存储与分组架构

- canonical 数据库 master.sqlite3 唯一：accounts(openid PK)、account_groups、group_members、tombstones、server_feedback、历史诊断。
- 不存在物理分库/分库路由；旧 accounts/sub-*.sqlite3 文件不参与运行。
- 逻辑分组只存在 canonical DB：group 命令管理成员关系；一个账号可属于多个分组。
- 账号注册统一走 db.register_account：校验 openid、幂等、userid 冲突显式报告、默认组、tombstone 不复活。
- 账号切换统一走 db.switch_account：config + accounts.json + DB active 一次完成。
- 执行判定与本地历史解耦：server_feedback 保存真实 retcode（字符串，保留前导零）；runs/account_daily/state 仅为诊断，不作为跳过依据。
- startup 不隐式导入 legacy；db init / db check --import-legacy 是显式迁移入口。
