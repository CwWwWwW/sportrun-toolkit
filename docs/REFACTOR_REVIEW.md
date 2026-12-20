# SportRun Toolkit 重构审查与逐模块计划

> 状态：静态审查与负责人交接核对完成。配置/路径、CLI/帮助、SQLite/storage 通用原语、纯离线规划、CLI/shell 循环消除与 privacy 纯脱敏已实施；第 5 模块仅静态契约审查、第 6 模块纯脱敏通过；第 7 模块静态边界审查 FAIL、打包风险仍未关闭。原第 5–7 模块的禁用/隔离/删除类计划已撤回，未重构的外部风险边界保留登记。  
> 审查基线：Git `da0c182 Local source snapshot baseline`（`master`；新增本文前工作树干净）  
> 审查日期：2026-12-20  
> 静态审查阶段范围：只读静态分析；当时交付物仅为本文，没有修改业务实现、测试、脚本、配置或打包文件，没有运行测试、CLI、构建、安装或任何业务命令，没有访问网络或真实服务，也没有采集/验证凭据、设备或运动记录。用户随后批准第 1 模块，相关离线变更及验证见第 8 节。

> **2026-12-20 最新范围变更（优先于下文冲突表述）：** 用户要求撤回“默认禁用/隔离真实功能”的设计，**所有既有功能保持默认开放，不新增禁用开关，不删除或迁移已有外部功能，不改变既有公开接口与默认行为**；涉及合成记录、身份模拟、风控的代码保持原样，不增强、不运行真实服务。此后仅重构配置、CLI、SQLite 存储和纯离线基础设施并补充测试。下文凡出现“默认禁用”“移入 quarantine”“LiveOperationDisabled façade”“默认打码”“移除生产功能”等与此冲突的要求，均已被本范围变更撤回；对应未关闭的外部风险仅登记，不再作为行为改造项。

> **阅读口径：** 第 8–32 节是逐阶段审查与交接的历史快照；若与当前源码或第 33 节最终跨模块复核冲突，以当前源码与第 33 节为准（尤其 §9/§20/§22/§25 的 startup/reload 与旧依赖计数）。

## 0. 审查方法、范围与限制

- 阅读了 `src/sportrun/` 的全部 Python 源码、`tests/` 的 32 个测试模块和 `conftest.py`、`pyproject.toml`、现有架构/运维/隐私文档、`requirements.txt`、CI、构建与入口脚本；运行时代码引用的工具和模板也做了静态核对。
- CLI、存储、外部边界、测试分别由四个只读子审查完成，主审复核关键行号、import 关系、敏感的落盘/提交范围及文档声明。未执行任何被审查代码。
- 凭据处理：只查看 `config/sportrun.json` 的**键名、类型、是否为空和长度**，未输出字段值；在内存中做过“哪些文件复用了当前配置值”的比对，只记录文件和字段名。本文不复述任何密钥、openid、userid、签名或请求载荷。
- 静态枚举到 35 个 `src/sportrun/*.py`、33 个测试文件（含 `conftest.py`）和 279 个 `test_*` 函数。**这不是测试执行数，更不是通过数。** 既有实测报告中的 216/219 项是陈旧快照。
- 初始复核 import 时发现四个运行时循环：`api ↔ device_resolver ↔ proxy_bridge`、`cli ↔ shell`、`credentials ↔ runner`、`db ↔ device`；其中 `cli ↔ shell` 已在第 26 节消除，当前剩余三组为 `api/device_resolver/proxy_bridge`、`credentials/runner`、`db/device`。这些是源码依赖环（含函数内延迟导入），不代表 Python 启动必然失败。
- **用户补充的基线验证（本审查未复跑）：** 基线离线测试为 **308 通过、1 失败**；唯一失败是 Python 3.11 下代理 `CONNECT` 响应为 HTTP/1.0，而测试固定期望 HTTP/1.1。该失败属于既有代理握手测试的版本/协议假设差异，不在第 1 模块 `config/paths` 范围内处理。用户同时报告 **Ruff 通过**。该报告只作为用户提供的基线证据，不是本审查或第 1 模块的独立测试结果。

## 1. 结论摘要

代码已经具备单库 schema、只读/写命令区分、设备与代理门禁、脱敏与审计等不少有价值的设计，不能把这些控制一并丢掉。但现状与“安全、可维护、可测试的离线 CLI”之间仍有四类必须先处理的差距：

1. **机密与产物边界失守。** 带真实值的配置和密钥样数据已进入本地 Git 基线；部分文档、`data/` 和当前发布脚本又会把敏感材料带入可分发范围。本文不复述值；在完成隔离、清理并由所有者另行轮换之前，应停止把该仓库/产物交给任何不受信任的通道。
2. **高风险能力直接连到统一入口。** 凭据采集、设备候选试探、自动写运动记录、调试器注入、环境安装、计划任务与系统工具调用都在同一 `src/sportrun` 包内，CLI 可用别名/任意参数入口或 `python -m` 到达。帮助文字仍引导这些流程。重构应先隔离为**默认禁用的边界**，而不是把现有逻辑包装得更“顺滑”。
3. **“只读/失败关闭/原子”的承诺被实现细节破坏。** 例如 `--dry-run`、`init --dry-run`、启动检查和查询仍可能写库/联网；导入、切换、设备闸门与迁移可能部分提交、吞错后宣称成功；代理校验实际主动直连第三方 IP 回显；缺失账号、损坏档案可按全局设备继续。
4. **测试与交付无法证明目标。** 测试有大量有价值的 mock 契约，但共享临时 DB、缺少全局网络/子进程阻断，并真实调用 `icacls`、`schtasks`、本地 socket/子进程；CI 仅覆盖 Python 3.11，只在 Ubuntu 做 ruff，不构建 wheel/发布包，也不检查产物泄密。`pyproject.toml` 的非 editable 安装形态缺少资源数据，文档的“可安装、CI 离线”均不完整。

**建议：先修文档真值与安全基线，再做模块化重构。除第 8 节已记录的第 1 模块外，本文所有代码变更均为提案；未获逐模块批准前不实施。**

## 2. 现状架构

### 2.1 依赖与数据流

图例：实线为 import/调用，带标签的虚线为写回、旁路或失败相关路径。图中没有凭据值。

```mermaid
flowchart LR
  classDef ui fill:#e8f0fe,stroke:#3b5bdb,color:#111
  classDef domain fill:#fff4e6,stroke:#d9480f,color:#111
  classDef store fill:#e6fcf5,stroke:#0ca678,color:#111
  classDef ext fill:#ffe3e3,stroke:#c92a2a,color:#111

  subgraph UI ["入口 / 展示"]
    CLI["cli.py<br/>main / dispatch"]
    HELP["cli_help.py"]
    SHELL["shell.py"]
  end

  subgraph DOMAIN ["领域 / 流程"]
    AF["autoflow.py"]
    RUN["runner.py"]
    MORN["morning.py"]
    MULTI["multirun.py"]
    VER["verify.py"]
  end

  subgraph STORE ["持久化与运行产物"]
    DB[("master.sqlite3<br/>accounts / groups / feedback / extra")]
    CFG[("config/sportrun.json<br/>设置 + 敏感字段")]
    MIR[("config/accounts.json<br/>work/sportrun_state.json")]
    WORK[("work/<br/>日志 · 租约 · 审计 · artifact")]
  end

  subgraph EXT ["外部 / 宿主边界"]
    API["api.py / proxy_bridge.py"]
    NET["SportRun 服务 / 第三方 IP 回显"]
    CDP["Node + WMPFDebugger / CDP"]
    OS["icacls / schtasks / 计划任务 / 下载"]
  end

  CLI --> HELP
  CLI --> SHELL
  SHELL -->|"回调 dispatch"| CLI
  CLI -->|"动态 import main()"| DOMAIN
  CLI -->|"启动检查 / 门禁"| DB
  CLI -->|"无条件 import / begin_command"| API
  AF --> RUN
  MULTI --> RUN
  MULTI --> MORN
  MORN --> RUN
  VER --> RUN
  RUN --> DB
  RUN --> CFG
  RUN --> WORK
  MULTI --> CFG
  AF --> CFG
  AF --> API
  DB -.->|"best-effort 写回"| CFG
  DB -.->|"best-effort 写回"| MIR
  RUN --> API
  MORN --> API
  VER --> API
  API -->|"业务请求经回环端口"| NET
  API -.->|"校验时主动直连"| NET
  RUN --> CDP
  CDP --> NET
  RUN -.->|"子进程 / 系统写入"| OS
  AF -.->|"子进程 / 系统写入"| OS

  class CLI,HELP,SHELL ui
  class AF,RUN,MORN,MULTI,VER domain
  class DB,CFG,MIR,WORK store
  class API,NET,CDP,OS ext
```

### 2.2 入口与失败路径（现状）

```mermaid
flowchart TD
  A["sportrun argv"] --> B{"版本 / 帮助 / flows 提前返回？"}
  B -->|是| B1["多数纯输出；db/account/group --help 仍导入业务模块"]
  B -->|否| C["expand/normalize 之后 startup_check"]
  C -->|"read_only 误判 / 非只读"| C1["ensure_master → DDL / 迁移 / 修复；异常常被吞"]
  C --> D["无条件 import proxy_bridge 并 require_scope"]
  D -->|ProxyGateError| E["rc=2；stderr；部分模式 stdout JSON"]
  D --> F{"设备 setup 闸门"}
  F -->|"缺 DB / 缺账号 / 配置异常"| F1["放行，交给 handler 自行处理"]
  F -->|"需解析"| E
  F -->|"通过或无需闸门"| G["import handler；sys.argv 替换后调用 main()"]
  G --> H["领域/适配器：网络、CDP、子进程、DB、配置"]
  H --> I{"外部响应 / 异常"}
  I -->|"000017 / 000016 / 000009"| J["部分路径硬中止；设备档案不变"]
  I -->|"其他业务失败 / 异常"| K["常变 NET_ERR / HTTP_x / 字符串；多处仍重试"]
  J --> L["写 LAST_RUN_RESULT / audit 等"]
  K --> L
  L --> M["stdout / stderr / JSON / rc 1 或 130"]
```

主要失败路径的代码证据：

- `cli.dispatch` 在模块参数校验前执行 `startup_check(apply=not read_only)`、无条件导入 `proxy_bridge`、检查设备闸门（`src/sportrun/cli.py:338-376`）；`proxy_bridge` 导入失败不在 `importlib` 的 rc=3 保护内。`shell.main(argv)` 带参数时忽略 `startup` 参数，`sportrun shell db info` 可能重复启动检查（`src/sportrun/shell.py:129-134`）。
- `_requires_business_gate` / `read_only` 用原始 token 做判断（`src/sportrun/cli.py:208-226,338-349`）；`--` 后参数、选项值、裸 `--dry-run` 都可能误分类。
- `runner.post` 把门禁异常也归入 `NET_ERR`；`_safe_json_request` 类似（`src/sportrun/runner.py:274-295,308-319`）。`server_errors.classify_server_error` 又把 `NET_ERR` 标为可重试，但调用方通常不按 `retryable` 决定是否重试（`src/sportrun/server_errors.py:33-58`，`runner.py:778-792,976-992`，`morning.py:188-203`）。
- 设备解析 `000017` 才继续下一候选、`000016` 等立即停的局部规则确实存在（`src/sportrun/device_resolver.py:95-186`）；但进入解析前存在 fail-open 路径，见 R-04/R-05。
- 表单/响应/异常被转成各种字典状态，`CLI` 只捕获部分 `SystemExit`/异常；`CommandError.exit_code` 从未被 CLI 采用，`errors.py` 的统一错误模型未接线（`src/sportrun/errors.py:22-27`，`cli.py:401-419`）。

### 2.3 现状数据所有权

| 数据 | 当前实际所有者/写者 | 现状问题 |
|---|---|---|
| `data/db/master.sqlite3` 及 `-wal/-shm` | `db.py` 的各函数；`accounts.py`、`groups.py`、`device_profiles.py` 等读写 | 声称唯一 canonical，但读函数也会经 `_master()` 执行 DDL/迁移；多连接隐式事务；没有统一仓储边界 |
| `config/sportrun.json` | `config.save_atomic`、`accounts._save_config`、`db.switch_account`、`credentials.sync_credential`、`keys.extract`、`repair`、`multirun._save_cfg/_restore` | 多写者，混有凭据、设置、身份指针和设备字段；有的直接 `write_text`，有的 best-effort 回滚；没有版本/锁/CAS |
| `config/accounts.json` | `accounts.py`、`credentials.py`、`multirun.py`、`db.switch_account`、`db._import_legacy` | 旧镜像又被当写源；账号切换/恢复不是单一事务 |
| `work/sportrun_state.json`、artifacts、日志 | `runner.py`、`verify.py`、`autoflow.py`、`privacy.py`、`opsec.py` 等 | 同目录混放状态、租约、审计、明文 artifact；`scrub_logs` 会重写所有 `.json`；没有单一写者 |
| 设备档案 JSON（在 `accounts.extra`） | `device_profiles.py` 整块读改写；设备注册与 setup 标记分多步 | JSON blob 无 CAS；注册提交后写 setup 失败即可绕过新账号闸门；损坏/残缺档案可回退全局设备 |
| 打包资源（example、注册表、目录、模板） | 仓库相对路径 + `paths.ROOT` + `importlib`/脚本 | `pyproject.toml` 只声明 `device_catalog/*` 包数据；普通 wheel 安装找不到 `config/`、`data/` |

## 3. 关键发现

### 3.1 阻断与高风险项

| 编号 | 发现与证据 | 影响 |
|---|---|---|
| **R-01** | `config/sportrun.json` 含非空敏感字段，且被 Git 基线跟踪（`git ls-files` 可证）；`.gitignore:29-30` 明确不忽略它，`SECURITY.md:3-4` 明示仓库含凭据与签名 key。`data/api_spec_raw.json` 中存在的密钥样值与当前配置的 `linekey`/`schoolkey` 完全相同（只做内存比对，不复述）。`docs/安全测试报告.md:25` 含 32 位十六进制密钥样字面量，`docs/实验数据模板.json:3-9` 也有密钥样值（不判定是否有效）。`tools/build_release.py:88-96` 会把含密钥样字面量的报告打包，`verify` 只扫描开发机路径（`:154-162`）。 | 本地 Git 历史、工作树、交接副本或发布产物都可能成为机密泄露面；即使删除键也不能清除旧提交。需所有者另行轮换与处置，离线重构不验证/生成/使用这些值。 |
| **R-02** | 高风险链都在可安装包内并有真实入口：`credentials.detect_current_credential/sync_credential` 经 `runner.get_wxlogin_code` 启动 Node/CDP；`runner.start_run/punch_card/stop_run/upload_trajectory/_do_run_inner` 与 `morning.attempt_run` 写业务记录；`device_resolver.verify_candidates` 试探设备候选；`bootstrap.download/run` 下载/pip/npm/启动调试器；`keys.extract`、`wxapkg`/`srlib` 写文件；`repair`/`privacy`/`opsec` 调 PowerShell、`schtasks`、`icacls`、剪贴板；`scripts/install_tasks.ps1:18-28` 注册计划任务。`api.py:151-181,283-326` 还允许任意 `invoke/call` 和 `--run-file`，`smoke` 不检查 `danger/verified`（`:248-280`）。 | 任何统一入口、别名或 `python -m` 都可到达高风险能力；帮助与流程提示还在引导这些流程。必须先变成显式禁用边界/测试替身；不得在本轮加强、实跑或验证成功率。 |
| **R-03** | 代理声明的“只连回环”不成立：`proxy_bridge._new_session`/`_ip_hash` 的普通路径会直连第三方 IP 回显（`proxy_bridge.py:81-125`），`require_scope` 每次也会调用 `probe_network`（`:390-422`）。通用 `request` 只拒绝 `proxies`，不限制 scheme/host 且不强制 `allow_redirects=False`（`:534-545`）；`api.request` 和 `runner.post` 也没有统一目标/重定向约束。`activate_after_device` 仅凭调用者进入即写入 `active + 000000`（`:517-531`），租约不含账号/设备标识。 | 与 `docs/PRIVACY_AND_TRACES.md:24`、`docs/部署指南.md:59` 的隐私承诺不符；产生额外第三方外联与源 IP 暴露；错误/伪装的调用者可“铸造”业务权限。即使当前未运行这些路径，目标设计也必须把它们放到禁用边界之后。 |
| **R-04** | 设备闸门 fail-open：`device.resolve_profile(cfg, account=None)` 直接回退全局配置（`device.py:223-235`）；`from_verified_profiles` 对残缺 verified 记录返回 `None` 后继续回退（`:159-203`）；CLI `_check_device_gate` 在无 openid、无 DB、查不到账号或配置读取失败时放行（`cli.py:238-265`）；`runner.reload_config` 对已删除账号 `get_account() is None` 不会拒绝（`runner.py:109-117`）。新入库先提交账号、后写 setup 标记（`accounts.py:29-49`，`credentials.py:203-214`），最后一步失败即无闸门。 | 非 canonical、残缺或已删除账号可能使用全局设备继续业务；破坏“新账号先解析、删除后 fail closed”的核心安全属性。 |
| **R-05** | 存储原子性与迁移承诺不成立：`_needs_migration` 对无 meta、空 meta、异常均返回 `False`（`db.py:189-212`），`_connect` 在版本检查前已建表/补列（`:69-186`）；`_migrate_schema` 多个 DDL/迁移异常被吞后仍写入 `schema_version=3` 与 `groups_migrated=1`（`:247-291`）。`import_data` 逐账号 `_upsert_account(..., commit=True)`，后续失败时已导入部分不回滚，且可产生 tombstone 与活跃账号并存（`:1287-1319`）；导入还会覆盖 active、丢 `runs.status/attribution/artifact_path`（`:1171-1176`）。`switch_account` 跨 config/镜像/DB 写后 best-effort 回滚并吞回滚错误（`:565-652`）。`set_account` 仅写 `status.*` 时不提交却返回成功（`:427-447`）。 | 一次异常/断电/占用可留下半迁移、半导入、半切换的状态，并误报成功；单库“唯一事实源”不能靠当前补偿逻辑成立。 |
| **R-06** | 只读/试运行/参数校验有副作用：CLI 先 `startup_check(apply=True)` 再模块解析（`cli.py:350-414`）；`db._master()` 每次 `ensure_master()`/`_migrate_schema()`（`db.py:235-296`）；`enumerate_accounts` 文档称只读却走 `_master`（`:937-961`）。`--dry-run` 被标成只读但不覆盖所有路径，`init --dry-run` 仍保存设置（`autoflow.py:312-325,342-364`），`--dry-run` 裸 flag 仍可触发写库；`runner.do_run(dry=True)` 仍在 `get_home/get_run_line` 联网之后才打印计划（`runner.py:838-877`）。`init` 在非 TTY EOF 时回退默认并保存，未要求 `--yes`（`autoflow.py:295-324`）。 | 用户/脚本以为只读的路径会改 DB、写配置或联网；权限误判与先副作用后报用法错误。 |
| **R-07** | CLI 契约和文档漂移：原生 `db/account/group --help` 仍导入 `requests` 和业务模块（`cli.py:315-325,364,400-419`），与“帮助不 import 业务模块”相反；`help db` 与 `db --help` 输出不同，深层 `help device resolve` 丢失子命令（`cli_help.py:653-667`）。文档/帮助列的 `--show-secret` 在 `db.py:1781-1813` 根本不存在（`cli_help.py:240-242`）；`verify` 无参数实际只做快照而非 compare（`verify.py:31-62`）；`account import` 未列在 `docs/CLI.md:34`。`_install_argparse_friendly` 永久改全局 `argparse` 类（`cli.py:96-135`）；`CommandError` 未接入；stdout/stderr、退出码在模块间不一致。 | 兼容性宣传不可信，脚本按帮助执行会失败；测试/维护需覆盖更多特例，帮助不是可靠的契约来源。 |
| **R-08** | 隐私/审计边界不完整：`privacy.mask_text/redact_obj` 依赖有限正则和精确键名（`privacy.py:18-25,51-76`）；`credentials`/`runner --check` 默认完整打印身份（`credentials.py:141-151,291-296`，`runner.py:1159-1164`）；`runner.py:1064-1074` 将原始 openid/userid 写入 artifact；`api.py:126-127` 的内存 log 与 `smoke` 原样响应、`opsec.trace_report` 原样 IP 出口均有泄露面。`privacy.harden_config` 不检查 `icacls` 返回码（`privacy.py:131-150`），`run_text` 吞非零退出码（`:42-48`）；`opsec.verify_audit` 可能创建 `.audit.key`（`opsec.py:80-144`），`purge` 把未成功的任务删除报告为成功（`:147-180`）；审计 key 与可写日志同目录，只能算完整性提示。 | 与“默认脱敏、配置加固、审计可验证”的文档承诺不符；终端/日志/AI 附件/测试快照可泄露身份，安全清理回执不可信。 |
| **R-09** | 外部安装/下载的校验不闭合：Node 摘要获取失败可继续解压、WMPF 缺 pin 摘要时仅警告、已有目录不再核对、npm 通知关闭环境变量未传入（`bootstrap.py:27-29,245-262,289-297,328-388`）。`tests` 不足以证明。 | 依赖源/网络/缓存受污染时可静默安装；与 `docs/OPSEC_MATRIX.md:10` 的校验声明不符。相关能力应在禁用边界内，不作为本轮可使用工具。 |
| **R-10** | 测试隔离/覆盖缺口：`tests/conftest.py:6-20` 每进程共享一个临时根，不复制真实配置这点正确；但无全局 socket/子进程/APPDATA 阻断，`test_privacy.py:41-59` 实际调用 `icacls`/子进程，`test_opsec.py:65-68` 调 `schtasks /Query`，`test_proxy_bridge.py:244-267` 启动本地 socket 并调用 `requests`；`test_opsec` 的 sandbox 漏 patch `AUDIT_KEY`。帮助纯性测试已提前导入业务模块（`test_cli.py:4,144-156`），不能发现 eager import；DB 测试缺 v1、失败注入、`import_data` 中途异常、备份恢复等；`test_single_db.py:48-50` 明确允许两个账号共用 userid，和文档的“冲突显式报告”范围不一致。 | 全量 pytest 不等于无外部副作用；“通过”无法证明安全不变量，需要在改代码前先修测试边界或只运行受控的最小测试集合。 |
| **R-11** | 交付链不成立：`pyproject.toml:10,25-29` 要求 Python ≥3.10，却只在 CI 用 3.11；包数据仅 `device_catalog/*`，`paths.py:7-16` 按源码树/冻结 exe 推导，`config.py:6-8`、`api.py:19-21` 依赖仓库下的 `config/`、`data/`，普通 wheel 无这些资源。CI（`.github/workflows/ci.yml:8-44`）两 OS 只测 3.11，Windows 不跑 ruff，不构建 wheel/exe；`requirements.txt` 与 `pyproject` 可选依赖不同步，`install.cmd:17-18` 安装 `[tools]`。`tools/build_release.py` 既未在 CI 执行，也会主动 `pip install pyinstaller` 且不检查密钥。 | “可安装、可重建、离线 CI”的文档被高估；发布回归只能在发布者本机发现，且可能把高风险工具/敏感文档带入产物。 |
| **R-12** | 路径与配置层脆弱：`paths.ROOT`、`config` 路径和 `db.DB_DIR/MASTER_PATH/BACKUP_DIR` 都在 import 时定型；`SPORTRUN_DB_DIR` 只移 DB 与备份，不移 config/镜像/legacy 输入（`db.py:22-25,1376-1382`），相对路径还依赖 cwd。`config.load` 吞掉已有文件的损坏/权限异常（`config.py:23-31`）；`load_strict` 也不校验字段类型。`accounts._save_config/save_accounts` 直接 `write_text`（`accounts.py:64-77`），`config.save_atomic` 无 fsync/无版本检查（`config.py:45-61`）。`docs/README_一键重建.md`、`docs/部署指南.md`、`docs/程序依赖与已知问题清单.md` 仍含 GUI/旧入口/旧参数。 | 测试难以重定向、进程间配置漂移、损坏配置静默降级；文档不能作为迁移依据。 |

### 3.2 其他可复现的存储/一致性事实

- `enumerate_accounts` 只排 `*`/`...`，不调用 `_valid_openid` 的 8–128 位校验，也不查 `tombstones`（`db.py:937-961,1434-1438`）；`_resolve_openid` 用 `LIMIT 1` 任取 alias/userid，与 `resolve_account` 的歧义报错不一致（`:926-934,1070-1088`）。`register_account` 不检查 alias 与其他 openid 冲突、不检查 userid 跨账号唯一（`:964-1044`）。
- `export_data` 多表独立 SELECT，无统一读事务；`backup_database` 只是非原子写 JSON（`db.py:1146-1267,1663-1675`），文档称“一致性备份”过高；`delete_all_databases` 逐个吞删除异常，部分删除后仍可能抛错（`:1708-1742`）。
- `device_profiles` 以读整个 `accounts.extra` → 改 → 覆盖的方式写入（`device_profiles.py:29-50`），并发丢更新；`save_verified_profile(..., retcode='000000')` 默认值无需真实响应即可标记 verified（`:127-180`），只能留在禁用/测试边界，不可被 CLI 直接调用。
- `db` 顶层依赖 `paths`，但函数内反向依赖 `config/device/privacy/runner`；`device_cli` 顶层拉入 `device_resolver → api → proxy_bridge → requests`。`autoflow` 顶层拉入 `runner`，而 `runner.py:31-35,149-153,573` 在 import 时创建 `work/`、重读配置并注册 `atexit` 钩子。帮助/诊断的“纯输出”因此依赖大量隐含副作用。

### 3.3 文档与代码差异对照

| 文档声明 | 代码事实 | 证据 |
|---|---|---|
| 帮助/版本纯输出，不 import 业务模块（`docs/CLI.md:16`、`docs/ARCHITECTURE.md:128,140`） | 顶层版本/顶层帮助/`flows` 基本成立；`db/account/group --help` 仍加载 `proxy_bridge`、`requests` 及业务模块；`guide` 经 `autoflow` 拉入有 import 副作用的 `runner` | `cli.py:315-325,364,400-419`；`autoflow.py:25-27`；`runner.py:31-35,149-153` |
| “只有回环、不回退直连”（`docs/PRIVACY_AND_TRACES.md:24`、`docs/部署指南.md:59`） | 主动对第三方回显做普通路径直连，不是失败后回退；通用请求没有强制目标/禁重定向 | `proxy_bridge.py:81-125,390-422,534-545` |
| 输出/日志默认脱敏（`docs/PRIVACY_AND_TRACES.md:9-10`） | 多个输出默认完整；artifact 与内存 log 保留原始身份/响应；文档 `docs/部署指南.md:66-71` 又明说默认完整，自相矛盾 | `credentials.py:141-151,291-296`；`runner.py:1064-1074,1159-1164`；`api.py:126-127,279` |
| 代理与设备“失败关闭”（`README.md:25,85,95`、`docs/CLI.md:57,69`） | 有局部严格规则；但缺 DB/账号/残缺档案回退全局、CLI 闸门放行；`activate_after_device` 不校验响应 | `device.py:159-203,223-235`；`cli.py:238-265`；`proxy_bridge.py:517-531` |
| 唯一 canonical DB、账号切换一次完成、读命令不写库（`docs/ACCOUNT_ARCHITECTURE.md:3-8,25-32,37,62-64`） | DB 不是配置/镜像的唯一写源；`switch_account` 是 best-effort 三写；`_master` 每次都迁移；`enumerate_accounts` 不符合排除 tombstone/非法 openid 的声明 | `db.py:235-296,545-653,937-961`；`credentials.py:191-250`；`multirun.py:128-165` |
| 迁移前快照、v1/v2→v3、失败不改原库（`docs/数据库.md:82-86`） | `_needs_migration` 异常/无 meta 可跳备份；未来版本拒绝前已建表；多个异常被吞仍标记 v3；只测到有 meta 的 v2 成功路径 | `db.py:69-212,235-291`；`tests/test_single_db.py:158-195` |
| `import-json` 只取 master、拒绝未来版本（`docs/ACCOUNT_ARCHITECTURE.md:50`、`docs/数据库.md:86`） | warning/拒绝未来版本存在，但导入是合并、非原子、可覆盖 active、丢部分列并产生 tombstone/账号冲突 | `db.py:1171-1176,1269-1323` |
| `db backup` 是一致性备份（`docs/ARCHITECTURE.md:130-133`、`db.py:1663-1675`） | 写的是多 SELECT 的非原子 JSON；SQLite backup 只用于迁移前/删除前内部路径 | `db.py:1146-1267,1678-1742` |
| CI 离线，不触网（`docs/ARCHITECTURE.md:15,121`） | 安装依赖本身要联网；测试会执行宿主命令、本地 socket 和 requests；ruff 只在 Ubuntu | `.github/workflows/ci.yml:10-44`；`tests/test_privacy.py:41-59`；`tests/test_opsec.py:65-68`；`tests/test_proxy_bridge.py:244-267` |
| 可安装、Windows 10/11、Python ≥3.10（`README.md:57,121-127`、`pyproject.toml:10`） | wheel 没打包 `config/`、`data/`；CI 只测 3.11；Linux job 与 Windows-only 运行说明并存 | `pyproject.toml:25-29`；`paths.py:7-16`；`.github/workflows/ci.yml:7-44` |
| `SECURITY.md:11-12` 的 `opsec --fix-profile`、非密码学 hash 链说明 | `opsec.py:246-258` 无该参数；实现已使用 HMAC-SHA256（可缺 key 回落 SHA256），文档互相矛盾 | `opsec.py:80-144,246-258` |
| 所有运行时产物写 `work/`（`docs/ARCHITECTURE.md:118`） | 还写 `data/db/`、`data/db-backups/`、`config/sportrun.json`、`config/accounts.json`、用户 artifact 等 | `db.py:22-24,217-219`；`accounts.py:64-77`；`runner.py:1064-1074` |

## 4. 目标架构与安全不变量

### 4.1 原则与依赖方向

目标不是把现有自动化“做得更强”，而是把它变成**可替换、默认不触达外部系统**的边界：

1. **内层纯、外层薄。** `domain` 只包含时间窗、参数校验、计划、状态模型等纯函数/策略；`application` 编排用例；它们只依赖 stdlib、错误类型和 `ports` 中定义的接口。`adapters` 实现接口；`cli`/文件/进程入口只做解析、展示和组合。禁止内层 import `cli`、`requests`、`subprocess` 或具体适配器。
2. **保持默认行为，仅记录边界。** 按最新范围变更，既有真实网络、Node/CDP、微信身份、设备校验、运动写入、下载/安装、计划任务、ACL、剪贴板等保持原接口和默认行为，不新增禁用开关、不删除或迁出功能；纯离线基础设施通过测试替身/静态检查验证，高风险能力不在本轮执行或增强，未重构的边界登记为遗留风险。
3. **数据单一所有者。** SQLite 是账号、分组、active 指针、反馈、诊断的唯一权威；JSON 只保存非权威设置/兼容输入；审计、日志、租约、导出各有单一写入者；内部通过 `RuntimePaths` 注入所有路径，不在 import 时读环境。
4. **先验证、后写入、可恢复。** 参数校验在副作用之前；读/计划/试运行不写文件不联网；写事务只在全部成功后提交；迁移前有已验证备份；任何半失败都返回结构化错误，不吞掉。
5. **默认不泄密。** 用结构化 allowlist 输出与异常；日志/审计/错误均不携带原始身份、密钥、URL 查询、响应 body；对本地完整身份展示改为显式选择（第 6 模块的破坏性变更需单独确认）。

### 4.2 目标流程图

```mermaid
flowchart TB
  classDef ui fill:#e8f0fe,stroke:#3b5bdb,color:#111
  classDef app fill:#fff4e6,stroke:#d9480f,color:#111
  classDef port fill:#f3f0ff,stroke:#7048e8,color:#111
  classDef adapt fill:#e6fcf5,stroke:#0ca678,color:#111
  classDef block fill:#ffe3e3,stroke:#c92a2a,color:#111

  subgraph PRES ["表现层（只做解析 / 展示）"]
    CLI["cli.py<br/>main / dispatch → command plan"]
    SH["shell.py<br/>会话循环 → 同一 command plan"]
    HELP["cli_help.py<br/>纯元数据 + 渲染"]
  end

  subgraph APP ["应用 / 领域层（无 IO 细节）"]
    USE["offline use cases<br/>status · plan · account/group · init(settings)"]
    RULES["纯规则<br/>时间窗 · 配额校验 · 账户选择"]
    CFGAPP["Settings service<br/>验证 / 原子写"]
    REPO["AccountRepository 接口<br/>事务 / 枚举 / 备份"]
    RED["Redaction / Audit 接口"]
  end

  subgraph PORTS ["端口（Protocol / DTO / 类型化错误）"]
    EXT["ExternalGateway"]
    OSI["OsIntegration"]
    FS["SettingsStore / Clock / Locks"]
  end

  subgraph ADAPT ["适配器与组合根"]
    JSONFS["JsonSettingsStore<br/>唯一写者 · owner-only"]
    SQL["SqliteAccountRepository<br/>唯一写者"]
    AUD["FileAuditSink<br/>append + HMAC 链"]
    DIS["DisabledExternalGateway / DisabledOsIntegration<br/>副作用前抛 LiveOperationDisabled"]
    FAKE["tests/fakes only<br/>合成请求/响应/时钟"]
  end

  subgraph BLOCK ["被阻断的真实外部面"]
    REAL["SportRun 服务 · 第三方回显 · 微信/CDP · 运动写入<br/>下载/安装 · 计划任务 · ACL · 剪贴板"]
  end

  CLI --> HELP
  CLI --> USE
  SH --> USE
  CLI --> CFGAPP
  USE --> RULES
  USE --> REPO
  USE --> RED
  USE --> EXT
  USE --> OSI
  CFGAPP --> FS
  REPO --> SQL
  FS --> JSONFS
  RED --> AUD
  EXT -.->|"生产只装配禁用实现"| DIS
  OSI -.->|"生产只装配禁用实现"| DIS
  EXT -.->|"仅测试注入"| FAKE
  OSI -.->|"仅测试注入"| FAKE
  DIS -.->|"抛错，不执行任何网络/子进程/文件写入"| REAL

  class CLI,SH,HELP ui
  class USE,RULES,CFGAPP,REPO,RED app
  class EXT,OSI,FS port
  class JSONFS,SQL,AUD,DIS,FAKE adapt
  class REAL block
```

图中 `Disabled*` 不依赖 `requests`、`socket`、`subprocess` 或凭据读取模块；它只做能力名检查并抛错。真实的旧实现若暂时保留作取证，也放在 `quarantine/`（不打包、不导入、不可从入口调用），不得成为生产适配器。

### 4.3 目标数据所有权

| 数据/目录 | 目标唯一写者 | 读写规则 |
|---|---|---|
| 包内只读资源（示例设置、静态元数据） | 构建系统生成、只读加载 | 通过 `importlib.resources`；不含真实配置与轨迹；不因运行时 cwd 改变 |
| `state/config/settings.json`（兼容期保留旧路径） | `SettingsStore` | 单一写者、临时文件 + fsync + replace；只存非权威设置与必要的机密字段；不存 canonical 账号状态/凭据的副本到 DB 之外的新位置 |
| `state/db/master.sqlite3` | `SqliteAccountRepository` | 写操作显式事务；读操作只读连接；schema v3 在本次重构中保持不变 |
| `state/audit/audit.jsonl` 与 key | `FileAuditSink` | 仅审计写者追加；`verify` 只读，不在缺少 key 时创建/替换；写前检查链完整 |
| 日志/导出/备份 | 各自专属 store；导出默认用户显式路径 | 明确命名空间、路径校验、包含边界；默认不写仓库目录 |
| `config/accounts.json`、旧 `work/sportrun_state.json`、旧 artifact | 无运行时写者 | 只有显式批准/备份后的导入读取；默认为只读 legacy 输入，迁移前不删除 |
| 路径解析 | `RuntimePaths`（构造后不可变） | `SPORTRUN_ROOT`、`SPORTRUN_HOME`、`SPORTRUN_DB_DIR` 的组合只在组合根解析一次并注入；具体环境优先级见第 5.1 节 |

### 4.4 错误模型与退出码

- 保留现有退出码：`0` 成功；`1` 运行/业务失败；`2` 用法或参数错误；`3` 命令加载失败；`4` 锁占用；`130` 中断。**被禁用能力属于合法命令的运行失败：`1`**，stderr 使用 `live_operation_disabled` 结构化错误；不新增可绕过开关，不伪装成“成功/空结果”。
- 新增内部错误基类（例如 `SportRunError`）及 `UsageError`、`ConfigError`、`StorageError`、`MigrationRequired`、`MigrationError`、`ProjectionError`、`AuditWriteError`、`LiveOperationDisabled`；`CommandError` 与既有常量保留兼容。
- 异常消息只使用安全模板：字段名、能力名、稳定错误码和文件相对路径；不把 URL、响应 body、配置值或 OS 输出直接拼进异常。`main` 统一兜底，已知错误走映射；未知内部异常输出通用信息并不泄露 traceback 内容（调试模式如需要，必须另经批准）。
- 交互会话与单次命令的中断语义分别固定：单次命令中断 130；交互会话中 Ctrl+C 取消当前命令后继续循环，EOF 退出 0。不要再混用。

### 4.5 必须由测试锁定的安全不变量

1. `--help`、`--version`、`flows`、未知命令以及 `resolve_request` 能判定的结构级用法错误（未知选项、模式互斥、缺值子命令）：不导入业务/网络/存储模块，不建库，不建目录，不联网，不启动子进程。**边界口径：** 各 handler 的 argparse 细粒度校验（如缺少必选参数、非法 choice）在 handler 被安全导入后执行；它不走旧启动/门禁/业务动作，但仍会加载该 handler 的模块，不能宣称纯导入，统一由局部友好错误与错误边界处理。
2. `plan/dry-run/status --offline` 等只读路径：0 次外部 port 调用、0 次写事务、0 次配置写入；所有参数在副作用前校验。
3. 按最新范围变更撤回“高风险命令默认禁用”的不变量：既有命令和兼容入口保持既有默认行为；本轮不执行真实服务，仅在临时资源上验证配置、CLI、存储和纯离线逻辑；未重构的外部风险单独登记。
4. 所有写事务要么完全提交，要么完全回滚；迁移未校验/备份/完成前不得提升 schema；失败绝不更新版本标记。
5. 账号的 canonical 选择只来自 DB；缺失账号、tombstone、损坏 extra/设备状态一律 fail closed，不回落全局设备。
6. 输出、日志、异常、JSON、审计、工件不含配置中的真实机密或任何原始身份；测试用合成哨兵值做反例。
7. 安装包/发布包白名单中不含真实配置、旧密钥样数据、原始 HAR/抓包、轨迹历史模板、真实运行状态或可触达的真实高风险工具。

## 5. 逐模块计划（按批准顺序执行）

### 5.1 第 1 模块：配置与路径

**目标：** 将“资源位置、可变状态位置、配置内容”分开并可由测试注入；本阶段建立严格读写原语和注入边界，严格读取在后续调用方迁移后才成为默认行为，不在这一步移动现有文件或让未迁移的调用方突然崩溃。

- **文件与符号：** `src/sportrun/paths.py`（保留 `project_root`、`ROOT`；新增 `RuntimePaths`、`resolve_paths`）；`src/sportrun/config.py`（保留 `read_json_file`、`load`、`load_strict`、`save_atomic`、`save`；新增 `ConfigError`、纯 `validate_settings` 和严格入口 `load_settings`）；迁移 `db.py`/`accounts.py`/`runner.py` 等调用方到注入的 layout 及严格入口留到各自模块，本阶段只提供兼容入口。
- **路径契约：** `RuntimePaths` 至少区分 `resource_root` 与 `state_root`，派生 `config_file`、`db_dir`、`backup_dir`、`work_dir`、`audit_file`、`audit_key_file`；`SPORTRUN_ROOT` 保留程序/资源根含义。**建议**新增 `SPORTRUN_HOME` 作为显式可变状态根；未设置时仍回退现有程序根，避免自动搬家。`SPORTRUN_DB_DIR` 保留兼容覆盖，但和 config/备份由同一个 `RuntimePaths` 解析并提示旧式分离风险。所有环境变量在组合根解析一次；不自动迁移/删除旧目录。
- **配置语义：** 缺文件 → example 默认；已有文件不可读/JSON 损坏/根不是对象/关键字段类型错误 → `ConfigError`，由新的严格入口 `load_settings` 与既有 `load_strict` 提供。保留 `load` 作为弃用的兼容包装，本阶段不改变其对旧调用方的容错语义；待 `autoflow/doctor` 等调用方在各自模块迁移到严格入口后，再停止使用并移除 `load`。未知键原样保留；`save_atomic` 以受限权限创建同目录临时文件、flush + fsync、`os.replace`，失败清理临时文件并向调用者抛错。真实的凭据值只在内存中作为敏感字段处理，不进入 repr、日志或错误。

| 维度 | 计划 |
|---|---|
| 保留的公开接口 | `project_root() -> Path`、`ROOT` 只读兼容别名；`read_json_file`、`load`（弃用兼容）、`load_strict`、`save_atomic`、`save` 同名同基本签名；新增严格 `load_settings`；`CONFIG_DIR/CONFIG_PATH/EXAMPLE_PATH` 暂保留为默认 layout 的只读别名（内部不再依赖其固定值）。 |
| 依赖方向 | `paths` 只依赖 stdlib；`config` 只依赖 stdlib + `paths`；不 import `db/device/cli/privacy`。上层只依赖 `RuntimePaths` 接口，不直接读环境。 |
| 输入 → 输出 | 环境映射/显式根 → 不可变 `RuntimePaths`；文件/映射 → 校验过的设置 dict；原子写 → 最终路径或 `ConfigError`。 |
| 错误 | `ConfigError`（JSON、权限、类型、写失败）；缺失文件和 example 默认不报错；CLI 默认映射 `1`；配置参数错误留给上层 `2`。 |
| 测试 | 全在 `tmp_path`，不复制真实配置；环境优先级/import 后变化/相对路径；UTF-8 BOM/GBK/坏 JSON/权限异常；严格入口对坏字段不静默降级、旧 `load` 兼容行为锁定；未知键往返；原子替换失败保留旧文件；异常/repr 不含合成密钥；`SPORTRUN_DB_DIR` 与 DB 备份一致性。 |
| 回滚 | 无数据搬迁、无 schema 变化；`git revert` 本模块即可；默认仍为旧路径。若 `SPORTRUN_HOME` 引起兼容问题，回退此新变量而不改任何磁盘布局。 |

**批准本模块授权：** 仅修改 `paths.py`、`config.py` 及必要的本模块测试/文档；不改数据文件。

### 5.2 第 2 模块：CLI / 帮助

**目标：** 把“解析、门禁分类、执行、展示”拆开；帮助/版本成为真正的纯路径；统一错误和退出码；把只读判定建立在已解析的命令计划上。

- **文件与符号：** `src/sportrun/errors.py`（保留常量/`CommandError`，补充类型化错误）；`src/sportrun/cli_help.py`（保留 `COMMANDS`、`COMMAND_NAMES`、`GROUP_ORDER`、别名/归一化函数及 `print_*`；文本文案与真实能力/参数对齐）；`src/sportrun/cli.py`（保留 `main`、`dispatch`、编码辅助；移除跨层门禁/启动副作用，委托新运行时）；`src/sportrun/shell.py`（保留交互词/提示，去掉对 `cli` 的回调成环）；新增 `src/sportrun/cli_runtime.py`（纯 `CommandPlan`/`resolve_request`/`execute_plan`，共享命令执行与错误转换）；可选新增 `cli_parser.py` 作为统一 argparse 错误/帮助格式的适配器。
- **解析顺序：** 先解析/校验完整命令计划（含 `--`、选项值、互斥模式），再决定只读/禁用/需要确认；随后才执行。帮助/版本/未知/用法错误在任何 handler import 之前返回。原生 `db/account/group --help` 也走纯帮助渲染，不再加载 `requests` 或业务模块。
- **清理：** 删除全局 `argparse.ArgumentParser` monkeypatch；在命令 parser 迁移完成后改用局部 parser 工厂。`shell` 通过 `cli_runtime` 执行而非回调 `cli`；`CommandError.exit_code` 接入；`Shell.main(argv, startup=...)` 的参数真正生效；无参数 `main()` 仍进入交互（保持现有契约），`dispatch([])` 仍只打印帮助。
- **文案修正（本阶段只修事实，不新增能力）：** 移除不存在的 `--show-secret`；`verify` 明确必须显式 `compare`；补 `account import`；深层帮助输出去重且不吞子命令；`--dry-run` 明确为“无网络、无写盘”；高风险命令在帮助中标注“重构后禁用/仅离线规划”，不再给出使用指引。`flows` 不再引导真实执行链。
- **门禁迁移：** CLI 不再无条件 `import proxy_bridge`、不再为所有命令跑 `startup_check(apply=True)`；业务 gate 放到对应 live adapter（第 5 模块）或应用服务。第 5 模块之前仍禁止运行任何会触达旧 handler 的命令。

| 维度 | 计划 |
|---|---|
| 保留的公开接口 | `cli.main(argv=None) -> int`（空 argv 仍交互；`[]` 与 `dispatch([])` 区别保留）；`cli.dispatch(argv, startup=True) -> int` 作为兼容包装；`shell.main(argv=None, startup=True) -> int`；`errors.EXIT_*`、`EXIT_MEANINGS`、`CommandError`；`cli_help` 的别名归一化/渲染/`COMMANDS` 数据及 `CliUsageError`；各命令模块 `main(argv=None)` 的基本约定。内部 `_requires_business_gate`、`_check_device_gate`、`_install_argparse_friendly` 可保留为过渡封装，待对应模块迁移后删除。 |
| 依赖方向 | `cli` → `cli_runtime`、`shell`、`cli_help`、`errors`；`shell` → `cli_runtime`，不反向 import `cli`；handler 采用惰性注册/导入；领域层不 import CLI。 |
| 输入 → 输出 | `argv`、stdin/stdout/stderr、环境编码 → 退出码 + 文本或 JSON；帮助渲染器 → 字符串/流（无 IO 副作用）。门禁/禁用结果使用结构化字段。 |
| 错误 | 用法 2，加载 3，锁 4，中断 130，禁用能力 1；已知异常统一到 stderr；正常结果 stdout；不打印原始异常/URL/配置值。`BrokenPipeError` 保持安静返回 0。 |
| 测试 | 干净子进程/import hook 验证帮助/版本/未知命令不加载 `db/runner/proxy_bridge/requests`、不建文件、不触网；命令计划表驱动覆盖别名、`--`、取值恰为 `help`、互斥 flag、`-y/-q`；stdout/stderr/退出码矩阵；`shell` EOF/Ctrl+C/SystemExit 字符串/嵌套 `shell` 不再重复启动；参数错误先于副作用。 |
| 回滚 | 仅代码回退；保留 `dispatch/main` 和旧别名包装，将新运行时保留为内部模块。无 schema/文件迁移。回滚时必须仍保留已批准的安全门禁和禁用边界，不可用回滚恢复真实外部执行。 |

**批准本模块授权：** 修改 CLI/帮助/交互层及测试；暂不接受任何真实执行回归验证。

### 5.3 第 3 模块：SQLite 存储

**目标：** 把 canonical DB 变成有明确事务边界、单一写者和可恢复迁移的存储；先保持 schema v3 不变，不新增表/列迁移，不自动搬库。

- **文件与符号：** 保留 `src/sportrun/db.py` 作为公共 façade 与 `db` CLI handler；拆分实现到 `src/sportrun/storage/connection.py`、`schema.py`、`accounts.py`、`groups.py`、`maintenance.py`。保留 `groups.py`/`accounts.py` 的命令入口，但将其 SQL/JSON 持久化细节移至本模块接口。`device_profiles.py` 改为调用本模块的原子 `update_account_extra`（移除自带整块读改写），实际设备验证写入在第 5 模块禁用。
- **连接与事务：** 数据库位置由 `RuntimePaths` 注入；读写连接显式 `BEGIN IMMEDIATE`，只读连接 `mode=ro` + `PRAGMA query_only=ON`；WAL/busy timeout 配置失败要可诊断；每个用例一个 unit of work；`set_account` 修复仅 `status.*` 不提交；禁止 `INSERT OR REPLACE` 重置未写字段（改 upsert/逐列更新）；设备 extra 的更新在同一事务内做 CAS/行内修改。
- **迁移：** 读打开绝不执行 DDL；旧版本返回 `MigrationRequired`。`db init/migrate` 显式执行：先只读识别版本（无 meta/空 meta/未来版本/损坏均 fail closed 且不改原文件）→ 用 SQLite backup 生成快照并打开验证 `PRAGMA integrity_check` → 排他锁 → 单事务迁移 → 校验成功后最后写版本标记。任何 DDL 失败都回滚并保留旧库；不再吞错。v1/v2 以真实结构的只读黄金样本覆盖；本重构不新增 v4。
- **Query / Import / Backup：** `db query` 使用真正只读连接，不再靠 SQL 前缀白名单（`WITH`/`PRAGMA` 可绕过或误伤）；`import_data` 先全量校验（结构、openid、tombstone 冲突、active 数量、alias/userid、组引用），单事务合并，不静默覆盖当前 active，补全 `runs` 字段；若要“替换恢复”另立接口/审批，不偷偷改语义。`export_data` 使用统一读事务快照；`backup_database` 产出经验证的 SQLite 快照（JSON 导出保留为明示的 `export`，不再称一致 DB 备份）；`delete_all_databases` 必须先用已校验备份并处理 Windows 占用/部分删除，项目失败显式可恢复。`check_consistency/verify_all` 增加 tombstone/active/引用/唯一性检查并修复报告不实字段。
- **权威性（存储边界内）：** 本阶段起存储 API 只承认 DB 为账号、状态、active 指针的权威；`config/sportrun.json` 不再作为新的持久化事实源，`accounts.json` 只读 legacy 导入。把运行时读取身份切实切到 DB，以及跨文件切换/投影的单一编排，留到第 4 模块完成；因此本阶段保留 `switch_account` 签名与旧投影，并把跨资源原子性列为第 4 模块验收项，不能宣称已解决。

| 维度 | 计划 |
|---|---|
| 保留的公开接口 | `ensure_master`、`ensure_account`、`register_account`、`set_account`、`set_status`、`archive_account`、`delete_account`、`set_active`、`clear_active`、`switch_account`；`get_account`、`resolve_account`、`show_account`、`list_accounts`、`enumerate_accounts`、`today_done`、`read_snapshot`；`add_run`、`set_daily`、`add_artifact`、`record_server_feedback`、`list_server_feedback`；组与成员相关 `list_groups/get_group/create_group/delete_group/add_account_to_group/remove_account_from_group/move_account/group_memberships/import_accounts_to_group/reconcile_groups`；`export_data`、`import_data`、`backup_database`、`delete_all_databases`、`check_consistency`、`verify_all`、`startup_check`、`db.main`。返回 dict/Path 的基本形状和 openid 主键/前导零 retcode 等语义保持。`_connect/_master/_migrate_schema` 等私有符号可迁移，不视为稳定 API。 |
| 依赖方向 | `storage` → stdlib + `paths` + 通用错误/领域类型；不 import `config/privacy/device/runner/cli`。旧 `db.py` 只做 façade/CLI；legacy JSON 读取迁到应用层或显式导入适配器。 |
| 输入 → 输出 | 注入的 `RuntimePaths` + 明确 DTO/参数 → 行、报告字典或原子写入；`import_data` 返回完整冲突/警告/计数，不返回未脱敏身份列表。 |
| 错误 | `StorageError`、`MigrationRequired`、`MigrationError`、`NotFound`/歧义（`ValueError` 兼容）、`BackupVerificationError`、`ConcurrencyError`；只读命令遇旧 schema 返回明确错误而非自动写。 |
| 测试 | `tmp_path` 独立 DB；v1/v2/v3 黄金样本（含无/空/坏 meta、旧 enabled/subdb、未来版本）；备份失败/损坏/不完整、DDL 中断、迁移异常注入均不改原库/不提升版本；`import_data` 中途异常全回滚、tombstone/active 冲突、字段完整往返；`set_account` status-only；只读连接前后文件/WAL/行不变；alias/userid 歧义；`BEGIN IMMEDIATE` 失败与并发写（离线本地线程/多进程）用临时库验证。 |
| 回滚 | 保持 schema v3 原样，旧代码可继续读；任何迁移前都留有经 `integrity_check` 的 pre-snapshot；回滚代码后从快照恢复或让新代码的迁移失败闸门阻断。不得在失败后手改 `schema_version`。 |

**批准本模块授权：** 修改存储实现/`db.py` façade 及专属离线测试；不修改配置中的凭据，不连接真实服务。

### 5.4 第 4 模块：领域编排

**目标（按最新范围变更）：** 只将可离线验证的规则/计划抽为纯函数和类型化结果，保留旧函数/入口接口与默认行为；不删除、不禁用真实运动、设备、凭据能力，不把它们迁出仓库。

- **文件与符号：** 保留 `src/sportrun/runner.py`、`morning.py`、`multirun.py`、`autoflow.py`、`verify.py` 的导入名与旧入口（作为薄 façade）；新增 `src/sportrun/application/planning.py`（窗口、时长、配额、批量计划）、`account_session.py`（账号解析/切换的跨资源事务编排）、`batch.py`（批次模型/冻结选择/锁协议）、`status.py`（离线状态汇总）、`results.py`（dataclass/DTO）。`accounts.py`、`groups.py` 改为应用服务/呈现的薄层。`repair.py`/`doctor.py` 仅保留只读诊断规则；任何修复动作在外部边界（第 5 模块）禁用。
- **规则保留：** 纯时间窗/配速/时长计算、账号枚举与批次冻结、未知组/歧义报错、分组关系规则可以保留并修正：非法 pace 不再默默折算；参数/时长边界返回类型化错误；`verify` 无默认 compare。
- **高风险内核保持原样：** `build_meters_array`、`jitter_trajectory`、`build_runpoints`、`_fallback_points`、`_sample_polyline` 等合成运动数据函数，以及 `do_run/_do_run_inner`、`start_run/punch_card/stop_run/upload_trajectory/clear_unfinished_run`、`morning.attempt_run/_attempt_run_inner`、`verify.snapshot`、`autoflow.run_auto`、`multirun` 的 `run` 分支，按最新范围变更**保持原实现和默认行为，不新增禁用、隔离或真实调用测试，不增强、不在本轮运行**；它们作为尚未重构的风险边界报告。
- **去全局化降级为后续可选：** 不强制移除 import 时 `WORK.mkdir`、`reload_config`、`atexit.register`；本轮仅做不改变默认行为的纯函数抽取。`LAST_RUN_RESULT`/`_ACTIVE_DETAIL` 与账号切换单一编排的现有实现保持，相关问题留作后续重构风险。
- **账号切换单一编排：** `AccountSession.switch_account()` 以 DB 事务提交 active 为权威；不再让 `multirun._restore`、`credentials.sync`、`accounts.cmd_delete/import` 各自写 config/镜像。兼容投影若保留只能由同一编排生成，失败显式报 `ProjectionError` 并在下次运行前阻断；运行身份从 DB active 读取，config 中旧 `openid/userid/schoolId` 只作只读迁移输入。删除/清空库后，运行上下文必须 fail closed。

| 维度 | 计划 |
|---|---|
| 保留的公开接口 | `runner.plan_duration`、`in_health_window`、`fmt_windows` 等纯规则保持签名与行为；`morning.minute_of_day`、`in_morning_window`；`autoflow.window_state`、宽松 `parse_pace` 兼容；`multirun._find`/参数解析；`runner.do_run`、`morning.attempt_run/main`、`verify.snapshot/main`、`autoflow.run_auto/status/init_wizard/main`、`multirun.main` 的名字、参数与默认行为均保持，不改成禁用错误。 |
| 依赖方向 | `application` → stdlib、领域模型、`errors`、`ports`、仓储接口；不 import `requests`、`subprocess`、`cli` 或具体 `runner/db` 实现。旧 façade 属最外层，只会向下调用应用服务/禁用边界。 |
| 输入 → 输出 | 显式 args + 注入的 repo/clock/ports + 不可变上下文 → `PlanResult`、`BatchPlan`、`StatusReport`、`AccountSelection` 等 typed dataclass（可 JSON 序列化，默认脱敏）；不再 print/exit/修改 `sys.argv`。 |
| 错误 | `UsageError`/`ValidationError` → 2；账号未知/歧义/不存在 → 2；`LockUnavailable` → 4；`PersistenceError` → 1；`LiveOperationDisabled` → 1；不把失败伪装成 skip/False 后继续。 |
| 测试 | 固定时钟下窗口/时长/学期边界；参数校验与错误码；批次开始枚举冻结、未知组、别名歧义、不读 legacy/镜像；`switch_account` 用真实临时 SQLite + fake 投影存储测试崩溃点/失败回滚；用 fake ports 断言所有 `plan/status/dry-run` 0 次外部调用 0 次写；import 后无目录/配置副作用的隔离进程测试；禁用入口在读取任何状态前抛错。不测试合成轨迹的真实性。 |
| 回滚 | 旧模块名/签名通过 façade 保留，数据格式无新迁移；可逐文件回退。回退时保留第 5 模块的禁用装配，严禁以恢复旧 `runner` 方法的方式重新开放真实执行。 |

**批准本模块授权：** 修改领域/应用编排及其离线测试；不把任何真实外部能力接入新接口。

### 5.5 第 5 模块：外部适配器边界（原默认禁用/隔离计划已撤回）

> 最新范围变更：本节早先的“默认禁用/移入 quarantine/不安装旧工具”等要求已撤回；既有外部接口与默认行为保持，不新增禁用开关、不删除功能。下列能力清单与研究性边界记录仅用于说明未重构的外部风险，不作为本轮代码改造项。

**目标：** 将所有网络、凭据、设备试探、运动写入、下载/安装、系统控制能力从生产可达面移走，只保留**不可执行的禁用适配器**与测试替身。这是本重构的安全闸门。

- **文件与符号：**
  - 新增 `src/sportrun/ports/external.py`（`ExternalGateway`、`OsIntegration` 协议/DTO/能力枚举）、`src/sportrun/adapters/disabled.py`（`DisabledExternalGateway`、`DisabledOsIntegration`、`LiveOperationDisabled`）、`src/sportrun/composition.py`（唯一组合根，生产只接线禁用实现）；真实旧实现移至 `quarantine/live_legacy/`，不进入 wheel/sdist/exe、没有 `__main__`、不被任何生产模块 import。
  - 外部 HTTP/代理：`api.SportRunAPI.request/invoke/smoke/start_run/punch_card/stop_run`、`proxy_bridge.require_scope/setup_port/test_current/activate_after_device/request/_ip_hash/_new_session`、`netcheck` 网络分支、`opsec.trace_report(api/egress)`。
  - 微信/设备：`credentials.detect_current_credential/sync_credential`、`runner.get_wxlogin_code/current_wechat_identity/stop_prereqs_ok`、`device_resolver.default_transport/verify_candidates`、`device_cli.resolve_account_device` 的验证分支；`device_catalog` 可作为纯静态目录展示保留（不生成/提交真实候选），但 `device resolve/use` 的写入不再接线。
  - 运动/同步：`runner._do_run_inner/start_run/punch_card/stop_run/upload_trajectory/clear_unfinished_run/mark_done` 的写路径、`morning.attempt_run/_attempt_run_inner/main` 执行分支、`verify.snapshot/main`、`autoflow.run_auto`、`multirun.main` 的非 plan 分支。
  - 安装/系统/文件：`bootstrap.download/run`、`_resource_opener`、`ensure_*`、`start_debugger`、`rebuild_registry`；`keys.extract`、`wxapkg`、`srlib.Wxapkg.save`；`repair.repair_tasks/device/creds` 等；`privacy.run_text/harden_config/clear_clipboard`；`doctor._run`；`nodeutil` 的 Node 执行；`opsec.purge(remove_tasks=True)`；`tools/cdp_wxlogin.js`、`tools/flue_universal.py`、计划任务注册与运行脚本。
- **接口形状：** `ExternalGateway` 只暴露高层语义（如 `http_request(request) -> Response`、`read_wechat_identity()`、`verify_device(candidate)`、`os_control(...)`）；DTO 明确 capability。禁用实现**不读取凭据、不验证参数中的 URL、不打开 socket、不启动子进程、不写文件**，直接抛 `LiveOperationDisabled(capability=...)`。不提供环境变量/feature flag/`--allow-live` 之类开关。旧模块名可保留禁用 shim；纯函数若要保留，不得接收真实凭据并能通向 live adapter。
- **测试替身：** `tests/fakes` 中的 `FakeExternalGateway` 只返回合成、固定、非敏感响应，用于验证应用层状态机/错误映射；绝不连接真实服务、不发真实请求、不写真实用户目录。`000017/000016/000009` 的“硬拒绝不重试”等有价值规则可用 fake 结果验证；不得用测试桩把 `activate_after_device` 或其他授权函数“铸造”成 active 生产状态。

| 维度 | 计划 |
|---|---|
| 保留的公开接口 | `server_errors.classify_server_error/ServerError`、`proxy_bridge.validate_port`、`ProxyGateError`、`device.DeviceProfile/build_profile/profile_issues` 等纯类型/校验；旧模块名和入口签名可保留为弃用 façade，但凡会触达外部系统的方法都只抛 `LiveOperationDisabled`。`SportRunAPI` 不再作为可实例化并请求真实配置的 live 客户端；纯注册表查询如保留，不得执行 `invoke/smoke/run-file`。 |
| 依赖方向 | `ports` → DTO/类型/错误，不依赖适配器；`application/domain` → `ports` 接口；`composition` 是唯一 import 适配器的位置；`adapters/disabled` 只依赖 `ports` 与错误。生产包静态 import 图中不得出现 `requests`、`socket`、`subprocess`、`nodeutil` 等外部实现（由测试锁定）。 |
| 输入 → 输出 | 高层请求 DTO → 禁用实现无输出并抛错；fake 实现 → 固定合成响应；不落盘、不回显入参。 |
| 错误 | `LiveOperationDisabled`（`code="live_operation_disabled"`、`capability`、安全中文说明）→ CLI rc=1；其他错误类型化但不透传底层原始响应/URL/凭据。 |
| 测试 | import 图/AST 静态测试；清空环境后逐一调用原 CLI 危险矩阵（`run`、`morning`、`multi run`、`auto`、`api smoke/invoke/call/run-file`、`creds`、`keys`、`bootstrap`、`device resolve`、`verify`、`repair` 外部对象、`opsec trace --egress`、`privacy --harden/--clipboard`、`opsec purge --remove-tasks`）断言禁用错误且在 DNS/socket/subprocess/文件写入之前发生；`socket`/`subprocess`/`import requests` 投毒测试；用 fake 过一遍应用层“拒绝不重试”的状态机，不执行真实调用。 |
| 回滚 | 回滚只允许到**仍带禁用装配**的上一已批准版本；保留旧实现仅供取证，不恢复入口、不加开关。若禁用适配器有误报/兼容性问题，修适配器/提示或调整 CLI，而不是回落真实调用。无数据库 schema 变化。 |

**批准本模块授权：** 移动/隔离旧实现到不安装的目录，添加禁用端口与静态/单位测试；**不允许**运行旧调用链或真实服务。这是不可用回滚重新开放的能力。

### 5.6 第 6 模块：隐私与审计

**目标：** 让“默认不泄密、日志最小化、审计失败可发现”成为代码事实，删除不可靠的“加固成功/已脱敏”假象。**默认打码属于有意的 CLI 输出变更，需在批准本模块时明确同意。**

- **文件与符号：** 新增 `src/sportrun/redaction.py`（纯 `RedactionPolicy`、`redact_text`、`redact_mapping`，密钥字段默认不可序列化/不可 repr）与 `src/sportrun/audit.py`（`AuditLog`、锁、追加/校验、legacy 格式判定）；保留 `src/sportrun/privacy.py` 的 `mask_text`、`redact_obj`、`redact_json`、`rotate_log`、`scrub_file`、`scrub_logs`、`harden_config`、`clear_clipboard`、`check`、`main` 和 `src/sportrun/opsec.py` 的 `audit_event`、`verify_audit`、`purge`、`trace_report`、`main` 作为 façade。移除生产路径中的 `PROFILE_PRESETS` UA 预设与“指纹修复”能力，移入 quarantine；保留纯 schema/一致性检查不涉及候选生成。
- **脱敏：** 用结构化字段 allowlist + 类型化 Secret 包装（repr/str 固定掩码，值不参与日志）+ 受控模式匹配兜底。禁止 `str(dict)`/`str(exc)` 直接输出带有密钥/响应的对象；异常由各层构造安全消息。`api.py` 的 raw log、runner artifact、smoke/netcheck 的原始 `retmsg` 不能在以后被重新启用为未脱敏写盘；相关旧数据只做显式、备份后的清理。输出策略（**建议并请求批准**）：除明确的本地交互式查看命令外，`db/account/status/creds/run check/auto` 等默认只显示 alias/掩码；完整身份仅在无日志、无管道、显式 `--show-identities` 时显示；`--show-secret` 不恢复（不存在的旧参数从文档删除），`--mask` 保留为兼容 no-op。日志/审计任何时候都不含原始值。
- **审计：** `audit.jsonl` 与 key 归 `AuditLog` 独占；追加前先验证链（坏链拒绝继续追加，不再把坏末行视为 GENESIS）；跨线程/跨进程锁；key 用独占创建并收紧权限；`verify_audit` **只读**，缺 key 或 HMAC 不匹配明确失败，不创建新 key；旧 SHA256 链只标 `legacy_unverified`，不冒充 HMAC 完整。HMAC 密钥与日志同目录不能对抗同权限恶意用户，文档必须只宣称“检测误改/损坏”，不宣称密码学不可抵赖。
- **清理/加固：** `run_text` 通用子进程执行移出生产；`harden_config`/`clear_clipboard` 改走禁用 OS 端口（不再返回假成功）；`privacy.check` 不再输出 ACL 原文/用户名；`rotate_log`、`scrub_file`、`scrub_logs` 仅处理允许的日志命名空间，跳过 SQLite、设置、租约、审计等结构化文件；先备份/原子写，报告每个失败而非 `ignore_errors`。`purge(delete_work=True)` 用路径边界+白名单，先 dry-run/确认，默认不删审计/key/DB/配置；`remove_tasks=True` 返回禁用错误，不再调用 `schtasks`。

| 维度 | 计划 |
|---|---|
| 保留的公开接口 | 上述 `privacy.*`、`opsec.*` 的既有名字/基本参数；`mask_text`/`redact_obj`/`redact_json` 返回脱敏字符串/对象，`audit_event` 返回可验证事件，`verify_audit` 保留 `{ok,events,...}` 形状并增加安全错误字段。`harden_config/clear_clipboard` 的函数名保留但抛 `LiveOperationDisabled`（或返回统一禁用结果，批准时锁定，不能假成功）。 |
| 依赖方向 | 脱敏/审计是纯逻辑 + 专属文件 store，只依赖 stdlib/`paths`/错误；不依赖 `runner/api/device`；调用方先脱敏再写日志，审计 store 再做一次自身 allowlist 防护。 |
| 输入 → 输出 | 文本/映射/事件 → 脱敏文本/规范化事件；审计事件 → 追加记录或 `AuditWriteError`；清理 → 逐文件结果与失败列表；导出默认不含 raw。 |
| 错误 | `RedactionError`（仅内部、禁止带原值）、`AuditWriteError`、`AuditIntegrityError`（链断/缺 key/HMAC 不符）、`UnsafePathError`、禁用 OS 能力 `LiveOperationDisabled`；任何清理部分失败必须非 0/抛错。 |
| 测试 | 全用合成哨兵密钥/身份，在临时根验证 stdout/stderr/异常/日志/审计/JSON/文件都不含哨兵；嵌套 dict/list、URL、query、异常 repr；审计篡改/截断/重排/坏末行/缺 key/只读 verify 不创建 key/旧 SHA256 标记；并发追加锁；清理白名单、symlink/越界路径、只读/占用失败；ACL/clipboard/schtasks 全部用 fake subprocess/OS 端口，不在主机真调。 |
| 回滚 | 审计格式向后兼容读取；不自动改写旧审计/日志，严格校验前先备份。回退代码不回退/删除 `.audit.key`、审计或凭据；若默认打码造成脚本兼容问题，回退 UI 默认前必须经单独批准，且不得恢复日志/异常中的明文。 |

**批准本模块授权：** 修改脱敏、审计、清理与检查逻辑及测试；默认打码改变属于本模块的显式待确认项。

### 5.7 第 7 模块：打包与 CI

**目标：** 让标准安装形态、发布包和 CI 与安全边界一致：资源可用、依赖最小、测试离线可证、产物不泄密且不携带真实外部入口。

- **文件与符号：** `pyproject.toml`（依赖、可选依赖、包发现、包数据、pytest/ruff 配置、`project.scripts` 保留 `sportrun = sportrun.cli:main`）；把只读运行时资源迁到 `src/sportrun/resources/` 并用 `importlib.resources` 读取（`paths.RuntimePaths` 接口已在第 1 模块预留）；`requirements.txt` 要么由 `pyproject` 派生并一致，要么删除重复真源；`install.cmd` 改为只安装运行所需包，不带 `[tools]`；`Makefile` 仅保留离线 `test/lint/check` 等，移除/拦截会跑业务或注册任务的 targets；`tools/build_release.py`、`scripts/build_release.ps1`、`tools/check_version.py`、`release_entry.py`、`scripts/*.cmd|*.ps1`；新增 `tools/check_release_artifacts.py`（白名单/泄密扫描，不打印命中值）。`.github/workflows/ci.yml` 更新矩阵与打包门禁。
- **安装与发布：** 轮子/sdist 内只包含运行代码、静态只读资源和许可证；`config/sportrun.json`、`accounts.json`、`data/api_spec_raw.json`、`docs/实验数据模板.json`、含密钥样字典的旧报告、真实轨迹模板、`work/`、数据库、quarantine 源码、`cdp_wxlogin.js`、flue 偏移生成器、真实任务脚本都不得进入发布包。冻结 exe 暂时保留为**可选**分发，只允许在 CI 的隔离构建 job 中产生；若资源/泄密/入口扫描任一失败则不发布。发布脚本不得自动联网安装构建依赖或自动发布；PyInstaller 版本固定并只由构建 job 安装。
- **CI：** 保留 push/PR；最小 `permissions: contents: read`，actions 固定到完整提交 SHA；OS/Python 矩阵覆盖 Windows 与 Ubuntu、最低 Python 3.10 与较新版本（至少 3.10/3.12），Windows 也跑 ruff；`ruff` 规则不只 `E9,F` 或至少明确新增安全规则范围。测试安装阶段允许在线装依赖，但测试执行必须由 `conftest` 的全局 socket/DNS/`subprocess`/用户目录/网络守卫和假适配器阻断；CI 不运行任何真实服务 smoke、跑步、晨跑、bootstrap、计划任务或主机 ACL/clipboard 操作。
- **新增门禁：** `check_version.py` 保留版本三处校验并在第 7 模块前不改版本；CI 增加构建 wheel/sdist 的静态检查、临时隔离安装后的 `sportrun --help`/`--version` 与只读 `db info`（空状态不建库）冒烟、资源加载、入口 import 图、产物敏感扫描和 ZIP CRC/白名单校验。版本号变更与发布说明在全部模块完成后单独提交。
- **文档：** 以 `REFACTOR_REVIEW.md` 为审查记录，逐模块批准时同步修正相关文档；第 7 模块统一清理仍提 GUI、旧参数、旧命令、离线 CI 或默认脱敏的表述。

| 维度 | 计划 |
|---|---|
| 保留的公开接口 | `sportrun` 安装命令、`python -m sportrun.cli`、`sportrun.cli:main(argv=None) -> int`、公开模块名与本文列出的兼容接口；`--version`/`--help` 的输出契约按第 2 模块校正后保留；包名/版本校验规则保留；Windows 绿色包目录名与校验和格式尽量保持，但内容白名单收紧。 |
| 依赖方向 | 构建/测试工具只做静态检查、隔离安装和离线冒烟，不 import 有副作用的业务模块；运行时不再依赖 `requests`/`pycryptodome` 等高风险旧链（由实际静态 import 图决定，若纯函数仍需则单独说明）；开发/构建依赖与运行/可选依赖分离。 |
| 输入 → 输出 | 源码/只读资源 → wheel/sdist/可选 zip；固定版本的构建工具 + 隔离环境；测试/CI → 退出码、报告、校验和，不输出秘密。 |
| 错误 | 缺资源、版本不一致、包内容缺项/越界/含敏感模式、安装后入口不可用、测试触网/起子进程 → CI 失败；构建脚本 fail closed，不沿用旧 dist 产物。 |
| 测试 | `tests/test_packaging.py` / `tests/test_ci_contract.py`：wheel/sdist 文件清单、`importlib.resources` 加载、无真实配置/quarantine/禁止工具；临时 venv 安装后帮助/版本/只读空状态（无网络、无真实用户目录）；版本一致性；Python 3.10 实测；Windows job 的 ruff 与脚本语法检查；socket/subprocess 阻断自检；产物扫描只报“命中”不输出值。 |
| 回滚 | 保留上一版通过门禁的发布资产与 SHA256SUMS；模块提交可回退，失败构建不得取用旧 `dist/` 冒充新产物；不发布、不覆盖远端发布；回退后仍保持禁用边界。 |

**批准本模块授权：** 修改打包/CI/文档与构建门禁；不运行真实业务命令，不做真实发布上传。

## 6. 迁移风险、批准门槛与回滚方式

> 最新范围变更：以下涉及“禁用/删除/默认打码/迁移真实功能”的条目不再执行；保留其中的数据备份、事务、离线测试、敏感信息不输出和回滚约束。

1. **最先处理的不是重写，而是边界。** 在完成第 5 模块前，任何自动化/脚本都不要调用 `sportrun` 业务入口；回归只用静态检查或已明确的无副作用单元测试。当前测试套件本身也会触发主机命令/socket，**本轮及后续验证都不能直接跑全量 pytest**，须先按测试模块把 fake/隔离门槛落地。
2. **机密处置独立于代码重构。** Git 基线 `da0c182` 已含敏感文件；删除工作树文件或把路径加入 `.gitignore` 不能清除历史。请仓库所有者另行决定凭据轮换、历史清理和访问权限；本轮不执行这些外部/破坏性操作，也不在本文复述值。在此之前不要推送、克隆到共享环境或构建可分发产物。
3. **数据不回退到隐式迁移。** 存储层所有迁移都先读版本、后校验且托管备份；失败就保持旧库并停止。v3 是本次唯一 schema 目标，不把新表/列需求夹带进来。任何修复步骤都不能通过手工改 `schema_version` 或静默重建空库来“解决”。
4. **行为变更要显式发布。** 旧 live 命令会从“执行”变成“结构性禁用（rc=1）”；默认身份展示可能从完整变为掩码；不存在的兼容参数会被文档移除。这些都是安全目标的一部分，需要逐模块批准、在发布说明中说明，并提供离线替代路径（只读状态、计划、账号/分组/DB 管理）。已有 Windows 计划任务指向旧脚本/入口时，升级后只应变成无害的禁用返回；本重构不自动删除或修改宿主机任务。
5. **每模块的回滚基线。** 以 `da0c182` 为起始基线，每模块独立小提交、独立测试和独立审查；回滚只回到上一批准模块，保留其已启用的安全不变量。数据类模块（第 1、3、4、6 模块）依赖具体备份/快照的先验证再变更；打包回滚使用已验证的旧版本资产，不把未验证的本地 `dist/` 当回滚材料。
6. **验证口径。** 所有“测试通过”必须注明是否执行、命令范围、Python/OS 和隔离条件；本文件中的 279 项只是静态枚举。不能用旧 `docs/安全测试报告.md` 的真实请求实测背书本轮离线测试，也不能用 mock 契约通过替代真实服务（本轮也不需要真实验证）。

## 7. 审批方式与下一步

静态审查的交付为本文；截至第 8 节，第 1 模块已按用户后续指示实施。请继续按顺序逐模块批准，例如：

> 批准第 1 模块：配置与路径。  
> 批准第 1–2 模块。  
> 第 2 模块修改意见：……

未获明确批准前，我不会修改下一模块，不会运行任何业务命令、测试、构建或联网操作。第 1 模块中新增 `SPORTRUN_HOME` 的兼容默认、第 2 模块的文档真值修订、第 5 模块将旧实现移出生产包、第 6 模块默认打码，均属于需要您明确确认的行为变更；若不同意，请在该模块批准时指出，我只会调整计划，不会擅自实现。

## 8. 第 1 模块实施记录（待审查）

**批准依据：** 用户要求完成静态审查后直接开始第 1 模块 `config/paths` 的离线重构并补测试，随后等待审查。本节仅记录该模块；第 2–7 模块未实施。

### 8.1 变更范围

- `src/sportrun/paths.py`
  - 新增不可变 `RuntimePaths`/`RuntimePaths.from_roots()` 与纯解析函数 `resolve_paths(env=None, *, frozen=None, executable=None, package_file=None)`；集中派生 `config_file`、`example_config_file`、`accounts_file`、`db_dir`、`backup_dir`、`work_dir`、`audit_file`、`audit_key_file`、`state_file`、`proxy_binding_file`。
  - 支持 `SPORTRUN_HOME` 显式状态根，保留 `SPORTRUN_ROOT` 资源根和 `SPORTRUN_DB_DIR` 兼容覆盖；不自动创建/移动/删除任何现有文件。`project_root()` 与 import 期 `ROOT` 保留。
- `src/sportrun/config.py`
  - 新增 `ConfigError(ValueError)`、红线字段 `Config` 映射（`repr`/`str` 中凭据字段打码）、纯 `validate_settings(cfg)`、严格 `load_settings(path=None, *, runtime_paths=None)`。
  - `read_json_file` 保留 UTF-8 BOM/UTF-8/GBK 回退，但读取/解码/语法错误转为不携带配置值的 `ConfigError`。
  - `save_atomic(cfg, path=None, *, runtime_paths=None)` 增加受限权限、标准 JSON 序列化、flush + fsync、同目录临时文件替换与失败清理；`save` 保持旧签名。`os.replace` 或 fsync 失败时旧文件不变、临时文件清理。
  - `load` 保留旧的容错语义作为兼容包装（不改变未迁移调用方）；`load_strict` 保留旧签名和导入期默认路径，但错误统一为 `ConfigError` 并校验已知字段类型。`load_settings` 是新严格入口：必须有 example，按注入 layout 合并并校验，未知键保留。
- `tests/test_config_paths_refactor.py`：新增 16 个离线测试，覆盖 layout 派生与环境优先级、`SPORTRUN_HOME`、冻结/源码回退、未知键往返、坏 JSON/错误类型/目录读取、字段名诊断不含值、`Config` repr/str 脱敏、旧 `load` 兼容、fsync/替换失败保留旧文件与临时文件清理。
- 本文件：补录用户报告的基线离线测试结果，并加入本节实施记录。

### 8.2 兼容边界与未做事项

- **默认路径不迁移。** `SPORTRUN_HOME` 只由新的 `resolve_paths`/`load_settings` 及显式传入 `runtime_paths` 的 `save_atomic` 使用；尚未迁移的旧调用方继续依赖 import 期 `ROOT`/`CONFIG_PATH`/`EXAMPLE_PATH`（与实施前相同）。把全部调用方切到注入 layout 属于后续模块。
- **`load` 仍容错。** 为避免在调用方未迁移前改变 `autoflow/doctor` 等行为，`load` 仍跳过坏层；使用 `load_settings`/`load_strict` 的路径才严格失败。`load_strict` 的类型校验只约束顶层已知字段（以及 `campus` 子项的已知类型），不校验业务范围/格式（如配速区间）。
- **不是 Windows ACL 加固。** `save_atomic` 在支持的平台对临时文件调用 `chmod(0o600)`；Windows ACL 可靠收紧仍由后续隐私/OS 边界模块负责，本模块不调用 `icacls` 或其他系统命令。
- 未修改任何业务编排、外部适配器、设备/身份模拟、运动/轨迹生成、数据库、真实配置值或发布产物；没有新增任何真实外部能力。

### 8.3 本轮验证（仅定向离线测试）

环境：既有 `work/test-env` 的 Python 3.11.15、pytest/ruff；测试根在 gitignored `work/pytest-run2/`。由于本机沙箱拒绝遍历 Python 默认生成的 0700 临时目录，测试进程加载了仅位于 gitignored `work/pytest-tmp/hook/sitecustomize.py` 的测试期目录权限适配；该适配只用于本轮测试运行，未修改仓库测试夹具或业务代码。

| 命令/范围 | 结果 |
|---|---|
| `pytest -o addopts='' -q -p no:cacheprovider tests/test_config_paths_refactor.py tests/test_config.py tests/test_version.py tests/test_architecture.py tests/test_single_db.py tests/test_device_runtime.py tests/test_cli.py tests/test_shell.py tests/test_p2_fixes.py::test_paths_env_override` | **118 passed in 8.55s**（其中新增 16 项、既有 `test_config.py` 4 项） |
| `ruff check src/sportrun/paths.py src/sportrun/config.py tests/test_config_paths_refactor.py` | **All checks passed** |
| `pytest ... tests/test_cli_runtime_refactor.py tests/test_cli.py tests/test_shell.py`（最终文案修正后） | **72 passed in 0.81s** |
| `ruff check src tests` | **All checks passed** |
| `ast.parse(..., feature_version=(3, 10))`（修改的 3 个 Python 文件） | 通过（语法级检查，不等同于在 Python 3.10 运行测试） |
| `load_strict()` / `load_settings()` 读取现有配置（只输出键数/问题数/是否打码） | 均成功，15 个顶层键、0 个类型问题、`repr` 含打码且未输出任何配置值 |

**未执行：** 未复跑用户报告的 308 通过/1 失败的全套基线，未运行产生该失败的代理 CONNECT 测试，未运行真实服务/业务入口/构建/发布。用户报告的基线仍是第 1 模块之外的独立证据；本轮 118 项通过不等于全套已通过。

### 8.4 回滚

本模块不移动或改写现有数据目录、不升级 schema、不改外部能力。回滚只需恢复 `paths.py`、`config.py` 与新增测试/本文记录到 `da0c182` 的前一状态（或反向应用本模块提交）；不会影响已有配置文件、数据库或审计数据。若后续调用方开始使用 `SPORTRUN_HOME` 后再回滚，需要按其模块记录切回旧路径，不能自动搬迁状态目录。

## 9. 第 2 模块实施记录（待审查）

**批准依据：** 用户确认第 1 模块复审通过后，明确要求继续第 2 模块 CLI/帮助的离线重构。以下仅记录第 2 模块；第 3–7 模块未实施。

### 9.1 Diff 范围

- 新增 `src/sportrun/cli_runtime.py`：冻结的 `CommandPlan`、纯函数 `resolve_request(argv)`、`execute_plan(plan, startup=True)`、`dispatch(argv, startup=True)`，以及门禁分类/错误展示的集中边界。`startup` 在当前模块为兼容保留的空参数（不再触发启动检查）；已加载 `runner.reload_config` 的跨层刷新也已移除，测试改为断言不触发。
- 新增 `src/sportrun/cli_parser.py`：`friendly_prog`、`friendly_argparse_message`、`friendly_hint` 和上下文管理器 `friendly_argparse()`；只在 handler/autoflow 执行期间临时替换 argparse 的错误和格式化方法，`finally` 恢复，不再永久修改进程中的 `argparse.ArgumentParser`。
- 修改 `src/sportrun/cli.py`：缩减为兼容 façade/入口；`main(argv=None)` 保留空 argv 进入交互语义，`dispatch(argv, startup=True)` 保留签名，`_requires_business_gate`、`_pick_output_encoding` 等既有内部测试点保留为包装。移除永久 argparse monkeypatch 和业务模块无条件顶层导入。
- 修改 `src/sportrun/errors.py`：增加 `SportRunError`、`UsageError`、`LiveOperationDisabled` 和只返回安全文本的 `public_message()`；保留 `EXIT_*`、`CommandError`。
- 修改 `src/sportrun/shell.py`：不再反向 import/call `cli.dispatch`，改为 `shell.execute_command()` → `cli_runtime.dispatch()` 的可替换接缝；`main(argv, startup=True, execute=None)` 对带参数路径真正传递 `startup`；移除交互启动时自动 `startup_check`/调试器/设备解析副作用；字符串 `SystemExit.code` 走安全转换。
- 修改 `src/sportrun/cli_help.py`：真正渲染多词帮助（如 `device resolve` / `db show`）；移除不存在的 `--show-secret`；把 `verify compare` 标成必须显式指定；帮助与 `flows` 增加安全阶段提示。
- 修改 `tests/test_shell.py`：为配合新增 `shell.execute_command` 接缝，将 3 处 monkeypatch 目标由 `cli.dispatch` 改为 `shell.execute_command`；并按已批准计划把“guide 调只读 startup_check”“dispatch 主动 reload runner”改为断言不再触发跨层副作用，其余断言未放宽。
- 新增 `tests/test_cli_runtime_refactor.py`：18 个测试函数（含 5 组参数化），覆盖干净进程帮助纯度、计划分类、保守只读标签、`multi` 全部走门禁、只读标签不能绕门禁、`--help` 作为选项值/`--` 后参数、深层帮助与文案、懒加载失败返回 3、argparse 三个方法恢复、`CommandError`/`LiveOperationDisabled` 运行时接线、shell 注入执行器与 stderr 输出。
- 文档真值修订：`README.md`、`docs/CLI.md`、`docs/USAGE.md`、`docs/部署指南.md` 删除 `--show-secret` 兼容宣传，补上 `account import` 与 `verify compare` 显式说明。`docs/REFACTOR_REVIEW.md` 同步补录用户基线及本节。
- 第 1 模块夹具补强：`tests/test_config_paths_refactor.py::test_legacy_load_stays_lenient_while_strict_entry_rejects` 现在把 `config.EXAMPLE_PATH` monkeypatch 到 `_resource_root(tmp_path)` 下的显式临时示例，不再依赖 conftest 复制进临时根的仓库示例；`pathlib.Path` 未再作为未使用 import 引入。
- 本模块 diff 没有修改 `src/sportrun/runner.py`、`morning.py`、`multi*`、`api.py`、`proxy_bridge.py`、数据库、设备/身份模拟、真实业务提交或发布产物。

### 9.2 保留/过渡语义

- **纯路径与边界口径：** 顶层版本/帮助、`help <命令>`、`db/account/group --help`（含更深子命令）、`flows` 以及 `resolve_request` 可判定的结构级用法/未知错误，均在业务模块导入前返回；`cli.py` 顶层只依赖 `cli_runtime` 与 stdlib。handler 级 argparse 缺参/非法 choice 仍在该 handler 安全导入后解析，不会执行任何 handler 动作，统一返回 2 并由仅当前调用有效的中文 argparse 适配输出；不把这类细粒度校验声称为纯导入。
- **过渡的 legacy 执行路径：** 本模块已移除 CLI/交互启动时的 `startup_check` 和已加载 `runner.reload_config` 副作用（对应测试已按批准计划更新）；`execute_plan` 只对 `handler`/`autoflow` 动作保留旧的代理/设备门禁，且这些不再出现在纯 `resolve_request`，也不再对帮助/版本/未知命令触发。门禁将在第 5 模块随适配器禁用而迁移，不能视为最终架构；启动时的数据库初始化/迁移将在第 3 模块显式化。
- **`--dry-run` 仍不是完全离线承诺。** 本模块只保证帮助/版本/用法路径无副作用；旧 `runner/morning` 的 dry-run 副作用及行写路径在第 4/5 模块修复前仍存在。帮助/`flows` 只增加安全阶段说明，文档没有宣称本阶段已完成外部禁用。
- **复审修正（默认拒绝的保守分类）：** `_is_read_only` 不再把 `proxy setup/test`、任意 `--dry-run`、`status --offline` 等未经证明的命令标为只读；当前只有显式的本地只读查看 `proxy status` 与 `net test --offline` 为 `True`，其余 handler/autoflow 默认 `False`。`requires_business_gate` 不再对 `multi plan` / `multi --dry-run` 豁免，`multi` 全部分支均需门禁；`read_only` 仅是说明字段，`execute_plan` 的门禁判定只读取独立的 `business_gate`/`device_probe`，测试显式验证把 `read_only` 改为 `True` 也不能绕过门禁。
- **第二轮复审修正：** 同步补齐值选项表（含 `--userid/--school/--note/--timeout/--from/--to/--profile-id/--platform/--target` 等），避免把选项值 `--help` 误当帮助；`flows` 改为仅列离线/只读步骤，帮助为高风险命令增加“仍含待隔离路径，不要执行”提示，并纠正 `run --dry-run` 的不实描述；`autoflow`/`proxy_bridge` 的懒加载失败统一返回 3、不泄露 traceback；shell 的错误与返回码改走 stderr；handler 的 `CommandError`/`LiveOperationDisabled` 输出稳定错误码。`startup` 明确为兼容空参数。
- **第三轮文案修正：** 复审指出 `flows` 仍包含会写库/落盘的 `db check`、`db export`，已全部移出，只保留帮助/安全阶段/后续步骤；高风险帮助提示扩展到 `detect/init/status/doctor/db/account/group`，测试覆盖 `help status/init/db delete` 与 flows 不含写命令。
- **`--show-secret` 不再被“兼容”。** 实际解析器从未支持它；本次从帮助和文档移除，没有新增任意明文开关。
- `autoflow` 参数语义、命令别名、stdout/stderr 主要文案、退出码及 `cli.main`/`dispatch` 签名保持；`friendly_argparse` 只改变错误/帮助格式化，不改变 argparse 的解析结果。

### 9.3 本轮验证

| 命令/范围 | 结果 |
|---|---|
| `pytest -o addopts='' -q -p no:cacheprovider tests/test_config_paths_refactor.py tests/test_config.py tests/test_version.py tests/test_architecture.py tests/test_single_db.py tests/test_device_runtime.py tests/test_cli.py tests/test_shell.py tests/test_p2_fixes.py::test_paths_env_override tests/test_cli_runtime_refactor.py tests/test_audit_fixes.py` | **163 passed in 9.13s**（第二轮复审修正后的最终定向节点） |
| `pytest ... tests/test_device_flow.py tests/test_proxy_bridge.py -k 'cli or business_gate or multi_plan or device_cli_has_no_manual or business_command_guard or business_guard or canonical_multi_plan'` | **24 passed, 42 deselected** |
| `ruff check src tests` | **All checks passed** |
| `ast.parse(..., feature_version=(3, 10))`（M2 相关 7 个 Python 文件） | 通过（语法级检查，不等同于 Python 3.10 实跑） |

仍使用既有 `work/test-env` 的 Python 3.11.15，并沿用第 8.3 节说明的 gitignored `work/pytest-tmp/hook/sitecustomize.py` 沙箱临时目录适配；没有真实网络请求/业务命令。用户/独立复审指出的只读分类、多账号门禁、帮助虚假承诺、懒加载错误边界、值选项误判、stderr 与兼容参数问题已修复并由上述测试覆盖。**独立只读子智能体 final review：PASS，无阻断项**；剩余非阻断项（`--` 与 MODE_GROUPS 提示精度、friendly_argparse 同线程 LIFO 限制、设备闸门脱敏）已记录留待后续模块。用户报告的完整基线仍是 308 通过/1 失败（代理 CONNECT HTTP/1.0 与测试期望 HTTP/1.1），该已知失败未在本轮复跑或改动。

### 9.4 回滚

仅需回退第 2 模块的 `cli.py`、`cli_runtime.py`、`cli_parser.py`、`cli_help.py`、`shell.py`、`errors.py`、对应测试和四处文档文案；第 1 模块 `paths/config` 保留。无数据/schema/外部状态变化；回滚不得被用来重新引入真实的永久 argparse 全局修改，也不改变第 5 模块将落地的外部禁用约束。

## 10. 第 3 模块实施记录（独立复审 PASS）

第 2 模块独立复审 PASS 后开始；最终独立只读复审为 **PASS，无剩余阻断**。计划中的 `storage/` 包拆分、RuntimePaths 注入、错误类型类层次与全量并发矩阵仍作为后续架构项保留。

### 10.1 已实施 Diff

- `src/sportrun/db.py`
  - 新增 `_read_master()`：只读打开、要求已迁移到 schema v3；读接口 `get_account`、`list_accounts`、`enumerate_accounts`、`resolve_account`、`show_account`、`list_groups`、`_group_row`、`group_memberships`、`list_server_feedback`、`today_done` 改用只读连接，不再借读路径执行 DDL/迁移。`check_consistency(fix=False, import_legacy=False)` 也使用只读连接；`verify_all` 不再先 `ensure_master()`。
  - `_init_schema` 在任何建表/补列前检查已有 `schema_version`，未来版本直接拒绝；`_needs_migration` 对缺失/空/损坏的元数据不再当作“无需迁移”，读取失败则拒绝修改。
  - `_migrate_schema` 对 `subdbs` 删除、`enabled/subdb` 删除、active 唯一索引创建不再吞错后照写 v3；DDL 失败会抛出并阻止事务提交。
  - `set_account` 仅修改 `status.*` 时显式提交；`import_data` 中每个账号 `_upsert_account(..., commit=False)`，异常统一 rollback，避免已导入账号留在半完成状态；同时跳过 bundle 内与 `tombstones` 冲突的账号。
  - `enumerate_accounts` 过滤 tombstone，改用完整 `_valid_openid` 校验；`db query` 使用 `_read_master()` + `query_only`，不再经写连接。
  - 新增 `_schema_ready()` 快路径：正常 schema v3 连接不再重复 CREATE/ALTER；`ensure_master` 只在新建/需要迁移时运行 `_migrate_schema`。
  - 迁移原子性修正：`_connect`/`ensure_master` 先用只读 `_schema_status()` 检查版本与 sidecar 前的状态，未来版本/坏元数据在写连接前拒绝；`_init_schema` 不再用会隐式提交的 `executescript`，改为显式事务内逐条 DDL，移除吞掉的补列异常；新建初始化与旧库迁移共用同一个 `BEGIN IMMEDIATE`，`_migrate_schema` 在失败时 rollback，成员复制不再吞错后标 v3；迁移前 SQLite 快照执行 `integrity_check`。
  - `backup_database` 改为 SQLite backup API 生成快照，并对快照执行 `PRAGMA integrity_check`；失败删除残缺快照。`delete_all_databases` 先把主库及 sidecar 原子移入回收目录，移动失败回退原位置，不改用“逐文件删除后才发现占用”；成功后再清理回收副本。
  - `import_data` 在本地已有 active 且与导入文件冲突时保留本地 active，并写入 warning，不静默切换当前账号。
  - 进一步收口：`backup_database` 改为同目录临时快照→`integrity_check`→`os.replace`，失败只清理临时文件并保留原目标；`delete_all_databases` 把 `-journal` 纳入移动集合，并在建新库/写 meta 失败时删除新文件、回移全部原文件（回移失败会报真实最坏状态），清理失败通过 `trash_remaining` 报告。`import_data` 在写库前做整包结构/openid/active 校验，使用 `BEGIN IMMEDIATE`，过滤 tombstone/无效账号的子表行，保留 runs 的 `status/attribution/artifact_path`，提交后仅做只读一致性检查，不再 purge `today_*`。`export_data` 改为只读连接+统一读事务；`read_snapshot` 走 `_read_master`；`check_consistency(fix=False)` 增加 tombstone/active/孤儿行/alias/userid 重复告警；`verify_all` 先检查 schema ready。
- 新增 `tests/test_storage_refactor.py`（11 个测试）：status-only 提交、导入后段错误全回滚、tombstone/非法 openid 排除、读枚举遇 v2 不迁移、未来版本在 DDL 前拒绝且无 sidecar、SQLite 备份完整性、active 冲突保留、全库删除移动失败回退、v2 迁移中途 DDL 异常全回滚、备份失败零修改。

### 10.2 本轮验证

| 命令/范围 | 结果 |
|---|---|
| `pytest ... tests/test_storage_refactor.py tests/test_single_db.py tests/test_enumeration_cli.py tests/test_new_features.py` | **41 passed in 1.73s** |
| `pytest ... tests/test_storage_refactor.py tests/test_single_db.py tests/test_enumeration_cli.py tests/test_new_features.py tests/test_device_runtime.py tests/test_device_flow.py`（最终） | **104 passed in 6.24s** |
| `pytest ...`（M1/M2/M3 定向合集，含上述四文件与 storage、config、CLI、runtime、audit 等） | **189 passed in 6.57s** |
| `ruff check src tests` | **All checks passed** |

### 10.3 尚未完成的第 3 模块事项（进入下一轮前必须处理）

- 尚未把 SQLite 实现拆成 `storage/` 包；当前通过 `_read_master()` 与局部事务修复收口，未完成计划中的完整 repository/连接工厂重构。
- 尚未完成完整导入预校验（重复 alias/userid、未来版本行的全部字段类型）与并发迁移锁/错误类型统一。
- 尚未补跑/记录第 3 模块的独立只读子审查；在这些事项闭环前不应将第 3 模块标记 PASS，也不继续第 4 模块。

### 10.4 独立只读审查结果（FAIL，待下一轮修复）

独立只读子智能体审查当前工作树后结论为 **FAIL，不可进入第 4 模块**。阻断项如下：

1. ~~`_connect` 在版本检查前执行 `PRAGMA journal_mode=WAL` 和建目录/连接~~（已改用只读 `_schema_status()` 预检；`test_future_schema_rejection_leaves_file_and_sidecars_unchanged` 覆盖文件字节与 sidecar 不变）。
2. ~~迁移仍非只读预检→校验备份→单事务；吞补列异常/迁移中途异常~~（已改为只读预检、校验迁移前快照、单一 `BEGIN IMMEDIATE` 内初始化+迁移，`test_migration_failure_mid_ddl_rolls_back_all_changes` 与 `test_backup_failure_aborts_migration_before_any_change` 覆盖）。仍未实现跨进程排他迁移锁。
3. `import_data` 在预检前经 `_master()` 可能迁移旧库；只回滚已开始 DML，不等于整包预校验后单事务；缺 runs 的 `status/attribution/artifact_path`，提交后 `check_consistency(fix=True)` 会再次写入/删除 `today_*`，tombstone 冲突也未覆盖全部子表。
4. `export_data` 仍走 `_master()` 且多表 SELECT 无统一读事务；`read_snapshot` 绕开版本门；`verify_all` 只做 integrity_check，不能当 schema/不变量健康检查。
5. `check_consistency` 只查重复主键等弱条件，不查 tombstone/active、孤儿引用、alias/userid 唯一性；`fix=True` 先独立提交清理，不是单事务。
6. `backup_database` 失败会删除已有目标，不是临时文件+验证+原子替换；`_backup_delete_files` 的 WAL/SHM raw copy 未经一致性校验。`delete_all_databases` 仅移动阶段可回退，新库创建/写标记/清理失败不还原原库，回退失败被吞，残留 trash 清理失败仍返回成功，且遗漏 `-journal`。
7. `device_profiles.py` 仍是整块 `extra` 读改写，无 CAS/事务内合并，存在确定丢失更新。

非阻断但明确的架构债：`storage/` 包拆分、RuntimePaths 注入、统一错误类型类层次、完整并发迁移锁与多进程测试尚未落地；第 2 模块已保持，未进入第 4 模块。

上一轮只读复审（迁移原子性修复后）为 **FAIL**；本轮已按 finding 继续修复备份临时目标、删除全阶段回退、导入预检/事务/runs 字段/提交后只读校验、只读导出/一致性告警。仍需独立复审确认是否关闭。**明确剩余：** `device_profiles` 整块 extra 读改写仍无事务内 CAS；`storage/` 包拆分、RuntimePaths 注入、跨进程迁移/导入排他锁、统一错误类型仍未完成。在复审 PASS 前不进入第 4 模块。

**最终更新：** 上述阻断已逐项关闭：`db.update_account_extra` 以 `BEGIN IMMEDIATE` 原子读改写 extra，`device_profiles` 所有写入口（含 `ensure_setup_required` 的检查+设置）均在同一事务内；import 在任何 `_master()` 前只读预检 group/alias/userid/alias↔openid/必要字段/tombstone，整包拒绝不建库；ownerless artifacts 合法往返；新增回归覆盖。独立只读复审最终 **PASS，无剩余阻断**。非阻断架构债：`storage/` 包拆分、RuntimePaths 注入、错误类型类层次、死代码 `_backup_delete_files` 清理、全量并发矩阵留待后续。

## 11. 第 4 模块实施记录（纯离线规划范围，独立复审 PASS）

### 11.1 已实施

- 新增 `src/sportrun/application/__init__.py` 与 `application/planning.py`：纯 stdlib 时间窗/晨跑窗/健康跑窗、`window_state`、`plan_duration`、严格 `parse_pace`；不 import requests/subprocess/sqlite3/runner/db。`autoflow.parse_pace` 的旧宽容行为保持。
- `runner.plan_duration`、`in_health_window`、`fmt_windows` 与 `autoflow.window_state` 保留原签名和默认行为，委托应用层纯函数。runner 原有导入期 work 目录创建、自动 `reload_config()` 与 `atexit` 注册已恢复。
- 新增 `application/results.py`（`AccountSelection`/`BatchPlan`/`StatusReport` typed dataclass）与 `application/batch.py`（纯 `find_account`/`select_accounts`/`validate_run_parameters`）；`multirun._find/_validate` 保留原签名并委托，保留歧义报错和参数边界语义。
- 新增 `application/status.py`（纯离线 `build_status_report`，无 DB/配置/审计/网络 I/O，返回 `StatusReport`）。
- 新增 `tests/test_application_planning.py`（7 个测试函数）：固定时间窗边界、晨跑仅周二至周五、时长/配速计算、planning 无 IO 依赖、冻结账号选择/歧义报错、批次计划 dataclass、参数校验、离线状态报告。

### 11.2 本轮验证

| 命令/范围 | 结果 |
|---|---|
| `pytest -o addopts='' -q -p no:cacheprovider`（全量离线测试，Python 3.11.15，gitignored 沙箱临时目录适配） | **389 passed in 19.77s** |
| `ruff check src tests` | **All checks passed** |

### 11.3 独立复审与范围边界

- 独立只读子智能体按最新“纯离线规划抽取、保持默认行为”范围复核：**PASS，纯离线范围内无代码阻断**。非阻断遗留：`plan_duration` 不可行区间的旧边界行为、若干规划输入边界测试缺口、`autoflow` 窗口常量重复定义。
- 根据用户最新范围变更，旧默认禁用/quarantine/`AccountSession`/新增 guard 要求全部撤回；未新增禁用开关、未删除功能，所有既有模块入口与默认行为恢复。未接入旧入口的新增纯函数保留为后续可用的纯离线接口。

### 11.4 最新范围变更后的回退记录（当前状态）

- 已撤回并回退本轮新增的全部“默认禁用/隔离”行为：`cli_runtime.disabled_capability()` 及其调用已删除；runner/morning/verify/autoflow/multirun 的禁用守卫、合成数据函数禁用、`runner.main` 提前返回已撤回；`runner` 原有导入期 work 创建/自动 reload/atexit 也恢复以保持默认行为。
- `tests/conftest.py` 的隔离 skip 清单与相关测试的禁用断言全部回退；除纯离线规划抽取（`application/planning/batch/results/status` 及 runner/autoflow/multirun 的纯函数委托）外，既有业务代码、外部入口和测试默认行为保持。
- 验证：回退后相关定向离线回归 **248 passed, 1 deselected**（ deselected 为已知 HTTP/1.0-vs-1.1 套接字用例），全仓 Ruff 通过。测试未运行真实服务。
- **尚未重构的风险边界（仅登记，不在本轮改动）：** 真实 HTTP/签名/设备候选/凭据采集/运动提交/同步/下载与系统控制代码仍在原位置并按默认行为可执行；`--dry-run` 的既有联网/写入副作用尚未修复；设备闸门/代理门禁 fail-open、默认完整身份输出、日志/审计脱敏缺口、合成运动数据生成与设备候选试探均保持原样；`LAST_RUN_RESULT`/`_ACTIVE_DETAIL` 和跨资源账号切换仍为旧实现。后续若重启这些方向，需重新获得用户明确批准，且不得在本轮测试中调用真实服务或增强这些能力。

### 11.5 范围收敛后的最终验证（当前）

- `pytest -o addopts='' -q -p no:cacheprovider`（全量离线测试，测试环境 Python 3.11.15，gitignored 沙箱临时目录适配）：**389 passed in 19.77s**。
- `ruff check src tests`：**All checks passed**。
- 当前可交付范围：配置/路径边界、CLI/帮助与错误边界、SQLite 存储原子性/备份/迁移/一致性修复、纯离线规划/batch/status 与相关测试和文档。
- 不再交付：默认禁用/隔离外部能力、账号切换会话重构、隐私默认打码、打包/CI 功能改造。原第 5–7 模块仅在需求重新授权时另立范围；本文件相关旧表述均以顶部范围变更为准。

## 12. 第 6 模块实施记录：privacy 纯脱敏（独立复审 PASS）

- **范围：** 仅修改 `src/sportrun/privacy.py` 的 `mask_text`/`redact_obj`/`redact_json`，保留公开签名；未改日志清除、审计链、运动记录、身份模拟、风控或外部适配器。
- **修复：**
  - `mask_text` 覆盖嵌入 JSON/文本键值（含双引号、单引号、JSON Unicode 转义键、URL query）、`Authorization`/`Cookie` 头、Bearer、JWT（含 padding/空签名/短签名）、32/40/64 位 hex，以及 `sign_key`、`auth_key`、`phone_no`、`email_address`、`device_id_hash` 等复合键；保留 `status_code`、`auth_enabled`、`mobile_time`、`sign_count`、`country_code` 等运营字段。
  - `redact_obj` 覆盖嵌套 camelCase/snake_case/前缀键（`X-Api-Key`、`MyApiKey`、`AccessKeyId`）、非字符串键固定占位、未知叶子 fail-closed、非内置深度类型安全降级、循环引用 `[circular]`、深度 8/9 边界及 2000 节点预算（敏感/非字符串 Mapping 条目也扣预算）。
  - `redact_json` 正常路径不调用不可信对象的 `str/repr`；NaN/不可序列化等回退固定合法 JSON `"****"`。
- **离线测试：** `tests/test_privacy.py` + `tests/test_privacy_redaction.py` 合计 **19 passed**；新增 `tests/test_privacy_redaction.py` 覆盖初始绕过、异常回退、循环/深度和三轮复审回归。
- **独立只读复审：** 经三轮 finding 修复，`review-m6` 最终 **PASS**；指出非阻断遗留为经验式 token 规则可能误伤 `device_model`/`phone_model`，以及自定义 Mapping 首次 yield 前工作量无法用节点预算限制。

## 13. 第 7 模块实施记录：打包边界静态审查与测试（不构建，最终未改打包）

- **最终交付：** 仅新增 `tests/test_packaging_boundary.py` 的 4 个静态离线测试：
  1. 静态检查 `pyproject.toml` 的 package-data 只声明 `device_catalog/*`，且 `src/sportrun` 下无真实配置/抓包/数据库/密钥文件名；
  2. 静态检查 `tools/build_release.py` 源码不提及已知真实配置/抓包/数据库路径、不使用 `copytree`；
  3. 静态检查 CI 文本没有调用发布构建命令；
  4. 静态检查 `.gitignore` 去注释后包含 `config/accounts.json`、`data/db/`、`data/db-backups/`、`work/` 四项运行数据规则；该检查不证明完整忽略策略，且 `.gitignore` 不是打包控制。
- **最终状态：** 依据用户最新指示（“第 7 模块仅完成静态安全审查及测试，不构建或发布任何包含高风险能力的产物；不要调整打包以迁移这些能力；记录现有清单测试的局限，汇报后停止”），此前临时做的 `build_release.py` 收窄、`setup.py`/`MANIFEST.in` 模块过滤和 `.gitignore` 追加均已撤回；工作树保留原打包配置不变。未运行任何构建、打包、PyInstaller、pip wheel/sdist、真实服务或真实配置读取。
- **验证：** 打包边界+隐私定向 **23 passed**；全量离线 **405 passed**；Ruff 通过。
- **现有测试局限（不得作为发布门禁）：** 它们只是源码/目录静态扫描，无法证明实际 wheel/sdist/绿色包内容，也无法阻止动态/间接复制或别名命令；未检查 Python 模块集合、归档成员或真实产物。`.gitignore` 不是打包控制。
- **未关闭风险：** 原 `build_release.py` 仍明确打包并校验 CDP/PIN/安装任务等高风险工具；`pyproject.toml` 自动发现仍会让 wheel/sdist 收集 `src/sportrun` 下全部模块（runner/keys/device_resolver/opsec 等）；CI 依赖安装仍联网，不能称为完全离线 CI。独立 `review-m7` 结论为整体 **FAIL**（仅绿色包临时 manifest 子范围曾被认可为关闭，随后按用户指示撤回修改）；不宣称第 7 模块通过，不再调整打包。

## 14. 通用 SQLite 存储原语抽取（storage/）

- **预审：** 只读子智能体先核对了 `db.py` 原语定义、全仓调用点和 monkeypatch 接缝，确认 `_migrate_schema_inner`、DDL、备份命名/回收站/领域存储策略必须留在 `db.py`；storage 不定义默认路径、不读环境变量。
- **新增：** `src/sportrun/storage/{__init__,connection,schema,transaction,backup}.py`，导出 `StoragePaths`、`connect_raw`、`connect_readonly`、`connect_database`、`schema_status`、`schema_ready`、`transaction`、`backup_snapshot`。
- **db.py 委托：** `_connect_raw/_ro_connect/_connect/_schema_status/_schema_ready` 保留原名称并委托 storage；`_schema_status` 把 `subdbs/groups_migrated` 领域就绪条件作为回调、把当前 `_ro_connect` 作为只读连接注入以保留测试 monkeypatch。`_init_schema/_migrate_schema` 的事务外壳改用 `storage.transaction`，完整 DDL/迁移 SQL 仍在 db。`ensure_master` 编排顺序与返回全局 `MASTER_PATH` 语义不变。`_backup_before_migration` 改用安全的 `storage.backup_snapshot`；`backup_database(out=None)` 恢复基线 JSON 导出/返回契约（默认 `db-*.json`，仅返回 `backup/exists/size`），用同目录临时 JSON+fsync+`os.replace` 保护旧目标；显式 SQLite 快照使用独立 `storage.backup_snapshot`。
- **测试：** 新增 `tests/test_storage_primitives.py` 覆盖显式 StoragePaths、只读连接/含空格井号中文路径、schema_status/ready、事务提交/回滚、备份失败保留旧目标与无临时残留、显式 SQLite 快照不触碰默认主库；原有 `test_storage_refactor.py` / `test_single_db.py` 保留为兼容回归并验证 JSON 备份可被 `import_data` 读取、归一化后返回契约、`delete_all_databases` 的 `backup_json` 指向 `.json`、JSON replace 失败保留旧目标。定向存储相关测试 **54 passed in 2.97s**；全仓 Ruff 通过；未运行真实服务或构建打包。
- **commit 故障补强：** 按复审提示，`storage.transaction()` 的 commit 异常会显式 rollback 后重抛；若 rollback 也失败则抛出明确报告双失败的 `RuntimeError`（从原 commit 异常链）。新增临时 SQLite 子类故障注入测试：提交失败后事务已回滚且同一连接可继续提交，以及 commit+rollback 双失败的清晰报错；存储相关回归更新为 **40 passed**。
- **范围：** 只修改 `src/sportrun/storage/`（新增）、`src/sportrun/db.py`、`tests/test_storage_primitives.py` 和本通用存储文档；未触碰 runner/device/credentials/网络/风控。

## 15. 全项目最终静态架构审查（对照基线 `da0c182`）

### 15.1 改动与受保护原始文件

- 审查时改动：20 个已跟踪文件、21 个未跟踪的新 `.py`/`.md` 文件；新增文件中无 `.json/.sqlite3/.db/.key/.pem`、无 `config/`/`data/` 新文件；`config/`、`data/`、`tools/`、`scripts/`、`.github/`、`pyproject.toml`、`requirements.txt`、`release_entry.py` 相对基线 diff 为空。真实配置/抓包仍为基线已跟踪内容，本 diff 未改也未新增。
- 受保护/高风险相关原文件有 diff：`runner.py`、`autoflow.py`、`multirun.py`、`device_profiles.py`、`privacy.py`。只读子智能体 `review-final-diff` 核对：
  - `autoflow.window_state`、`multirun._find/_validate`、`runner.plan_duration/in_health_window/fmt_windows` 仅委托纯规划函数，未改执行/身份/风控/合成数据算法；
  - `device_profiles` 仅把 extra 写入改为 `db.update_account_extra` 原子事务；
  - `privacy` 仅改动纯脱敏函数（第 12 节）；
  - `runner.py` 曾发现 `reload_config()` 导入期位置被无意搬移；已恢复到基线的 `_require_runtime_context` 后位置，当前 runner diff 只含纯规划委托/import。
- 未变（与基线一致）：`credentials.py`、`keys.py`、`device_resolver.py`、`morning.py`、`verify.py`、`api.py`、`bootstrap.py`、`wxapkg.py`、`opsec.py`、`nodeutil.py`、`proxy_bridge.py`、`srlib.py`、`accounts.py`、`device.py`、`device_cli.py`、`device_catalog.py`、`groups.py`、`proxy_cli.py`、`repair.py`、`doctor.py`、`server_errors.py`、`netcheck.py`、`__init__.py`。

### 15.2 接口、路径与依赖

- AST 对比基线：没有公开顶层函数被删除；`cli.main`、`cli.dispatch`、`config.load/load_strict/save/save_atomic`、`paths.project_root/ROOT`、`privacy.mask_text/redact_obj/redact_json` 等既有调用形式保留。新增参数为可选/关键字：`shell.main(..., execute=None)`；`db.backup_database(out=None)` 已恢复基线签名与 JSON 契约。新增 `Config/ConfigError/RuntimePaths/StoragePaths/storage.*/application.*`。
- `db.DB_DIR/MASTER_PATH/BACKUP_DIR` 仍在调用时从 db 模块全局解析，测试 monkeypatch 接缝可用；`db._connect(path)` 与 `storage.backup_snapshot(source, target)` 支持显式路径，`storage` 不读环境变量、无默认路径。
- 新 `storage/` 只 import stdlib 与包内模块；`application/planning/batch/results/status` 只 import stdlib/纯内部模块，无反向依赖、网络或存储实现依赖。旧 `db`/`runner` 的跨层反向 import 与高风险路径属于最新范围保留的遗留债务。

### 15.3 交叉审查发现的兼容性差异（需签收）

- `review-final-arch` 初审指出并通过本轮修复关闭的两项：`cli_help` 仍写“第 5 模块默认禁用/不要执行”的已撤回文案（已改为授权/边界提示并更新测试）；`runner.py` 无意搬移 `reload_config()`（已恢复基线位置）。
- **主审兼容性阻断已修复：** `backup_database(out=None)` 恢复基线 JSON 导出和 `backup/exists/size` 返回契约，默认 `BACKUP_DIR/db-*.json`，目标同目录临时 JSON + fsync + `os.replace`，失败保留旧目标、清理临时文件；`delete_all_databases` 的 `backup_json` 再次指向 JSON（另将 `_backup_delete_files` 作为 `backup` 字段）；迁移前/删除前 SQLite 备份与显式 `storage.backup_snapshot` 保持独立。新增 `test_backup_database_restores_importable_json_contract`、`test_backup_json_replace_failure_preserves_existing_target` 及 delete_all JSON 断言。
- **仍存在的已批准行为差异，等待用户签收或另行要求恢复：**
  1. `cli_runtime.execute_plan/dispatch` 不再执行基线的 `db.startup_check`，`startup` 参数保留签名但无旧启动检查语义；长驻 shell 的每次 dispatch `runner.reload_config()` 刷新也被移除（M2 的既有批准设计）。交互 shell 在外部 config/creds 改动后可能使用旧 runner 快照。
  2. `multi plan/--dry-run` 当前仍被旧代理/设备 business gate 覆盖，而基线只对非 dry-run 要求；这是 M2 的保守门禁分类，安全方向收紧但默认执行契约改变。
  3. `read_json_file` 错误包装为 `ConfigError`（其继承 ValueError）是已记录的 M1 兼容性差异，靠旧异常精确类型的调用方需检查。（`backup_database` 的 SQLite 兼容阻断已恢复为 JSON；`multirun._validate` 的 int pace 参数回归已在第 16 节修复。）
- 结论：在“严格默认行为不变”口径下不能宣称完全通过；按此前逐模块批准记录，第 1/2/3/4/6 模块的已实施范围已通过各自复审，第 7 模块仅为静态审查/测试且整体 FAIL。用户需决定是否签收上述 M2/M3 兼容性差异，或要求恢复启动检查、交互刷新及 multi dry-run 基线门禁语义。

### 15.4 本轮验证与未验证清单

- 本轮最终验证（仅离线临时库/合成值）：全量 **413 passed in 21.39s**；关键 CLI/runner/storage 定向 **97 passed**（主审兼容性修复前）；JSON 备份修复后存储定向 **54 passed**；全仓 Ruff 通过。
- 未验证：真实网络/代理出口/第三方 IP 回显、真实微信身份/CDP/设备探测、真实运动记录/虚构记录服务端接受性、风控/封禁边界、ACL/计划任务/剪贴板系统副作用、wheel/exe 构建安装、真实配置/data 行为、Python 3.10 实跑、多进程/WAL/Windows 文件占用与崩溃恢复。只读子智能体未运行测试/构建/网络；本轮主执行仅运行上述离线测试与 Ruff。

## 16. 第 4 模块 application 最终复审

- **独立复审：** `review-m4-final` 初始 FAIL，指出 application `validate_run_parameters` 拒绝 float/Decimal pace，并用 `float(km)` 隐式接受字符串；修复后最终只读复审 **PASS，无剩余阻断**。
- **修复：** 仅改 `src/sportrun/application/batch.py` 与 `tests/test_application_planning.py`（未改 runner/multirun 原始代码）：恢复旧数值比较语义，非法 pace/km 类型返回原错误消息；`select_accounts` docstring 明确为空 spec 全选的新离线 API，不是旧交互 `_select` 的替代；新增 float/Decimal、边界、None/str/NaN/inf/超大整数、唯一/未知/歧义 find 测试。
- **验证：** application 及相关定向 **34 passed**；全量离线 **415 passed in 21.93s**；Ruff 通过。未运行真实服务、构建、身份模拟、合成记录或风控。
- **非阻断遗留：** `select_accounts`/`BatchPlan`/`build_status_report` 仍为仅测试使用的离线 API；`planning.in_health_window(0)` 与旧 runner 对 0 的差异由 wrapper `ts or None` 维持现有调用契约；窗口边界/`fmt_windows` 仍有后续测试加固空间。

## 17. 第 5 模块外部边界静态契约审查

- **审查范围与方式：** 只读复核基线 `da0c182` 对照当前工作树；只读子智能体 `review-m5-contract` 交叉复核。不修改/迁移网络、身份模拟、虚构记录、风控原代码，未运行真实业务。
- **改动边界：** `proxy_bridge.py`、`device_resolver.py`、`api.py`、`bootstrap.py`、`credentials.py`、`keys.py`、`nodeutil.py`、`wxapkg.py`、`srlib.py`、`netcheck.py`、`morning.py`、`verify.py` 相对基线无 diff；指定范围仅 `runner.py` 有纯规划 import 与三个包装委托，签名/参数/异常/默认语义均未动。
- **公开契约：** AST/源码核对显示外部边界公开顶层函数与类签名相对基线无变化。关键异常契约未动：`ProxyGateError(RuntimeError)`（`proxy_bridge.py:34`）、`ValueError` 端口/身份/密钥校验（`proxy_bridge.py:57-63`、`device_resolver.py:19-25`）、`api.request` 的普通异常返回 `{'error': ...}`（`api.py:114-128`）、`verify_candidates` 的 status 字典（`device_resolver.py:95-186`）、`ready` 只吞 `ProxyGateError` 返回 bool（`proxy_bridge.py:548-553`）。
- **依赖方向：** 新增 `runner → application.planning` 为单向且 planning 仅 stdlib；既有环仍保留：`device_resolver` 顶层依赖 `api/proxy_bridge`，`api` 顶层依赖 `proxy_bridge`，`proxy_bridge._service_probe` 延迟依赖 `device_resolver/config/db/device`；`credentials → runner` 且 `runner.get_wxlogin_code` 延迟依赖 credentials。未新增环或反向依赖。
- **风险/文档漂移：** `cli_help.py` 对 `multi plan/--dry-run` 的“只打印计划/不执行”文案未说明 business gate 仍可能通过 `proxy_bridge.require_scope` 做网络探测；这是第 2 模块既有差异，记录为文档风险，未在仅审查的第 5 模块修改。`REFACTOR_REVIEW.md` 早期 `api ↔ device_resolver` 表述不够精确（实际三节点环），以本节说明为准。
- **未验证高风险边界（保留，不修改）：** 第三方 IP 回显/普通路径出口检查、代理 scope 探测、`activate_after_device`、通用 request 目标/重定向限制不足、真实 `getHome` 设备候选试探、`wx.login`/authLogin 身份链、本地微信缓存 key 读取、子进程/下载/调试器、node/包解密、`runner`/`morning`/`verify` 的真实运动提交/结果写入。真实网络/TLS、微信身份/CDP、设备探测、服务端接受性、风控/封禁、ACL/系统副作用均未验证。
- **结论：** 第 5 模块仅静态契约范围 **PASS**（无新增签名/依赖破坏）；不代表上述外部能力安全或可用。本轮未新增代码改动或测试运行；沿用第 4 模块最终验证的全量 **415 passed** 与 Ruff 通过记录。

## 18. 第 6 模块纯脱敏复核（本轮）

- **范围：** 仅修改 `src/sportrun/privacy.py` 的 `mask_text`/`redact_obj`/`redact_json` 及 `tests/test_privacy_redaction.py`；日志清理、审计链、受保护源码未改，第 7 模块本轮未改打包配置。
- **本轮修复：** 复数敏感键归一化（`accessTokens`/`refreshTokens`/`secrets`/`cookies`/`tokens=`）；非敏感键的双引号/单引号字符串值若包含转义、引号或反斜杠则解码后递归脱敏（JSON-in-string、str(dict) repr、多层编码，深度上限 8）；URL userinfo 与百分号编码键/分隔符（`%5F`、`%3D`）脱敏。
- **测试：** 新增复数、嵌套双引号/单引号 JSON-in-string、encoded URL/userinfo 用例；`tests/test_privacy.py + tests/test_privacy_redaction.py` **20 passed**；全量离线 **416 passed in 21.84s**；Ruff 全通过。
- **独立复审：** `review-m6-recheck` 经三轮 finding 修复后最终 **PASS，无阻断**。非阻断边界：`token_time`/`password_time` 等敏感 token 后跟 BENIGN 后缀词的键名豁免仍不看值类型；URL 键首字符起全百分号编码（如 `%74oken=`）、编码冒号（`%3A`）、无密码或无 scheme 的 userinfo 尚未覆盖；良性字符串重编码可能规范化原有转义。

## 19. 第 7 模块边界静态复核（不构建）

- **本轮范围/结果：** 只读子智能体 `review-m7-recheck` 复核 `tests/test_packaging_boundary.py`、`pyproject.toml`、`.github/workflows/ci.yml`、`tools/build_release.py`、`.gitignore` 与文档；未修改打包配置、未构建或发布、未迁移受保护能力。静态边界总体 **FAIL，仍未关闭**。
- **复核事实：** `pyproject.toml`、CI、`tools/build_release.py`、`.gitignore` 相对基线均无 diff；无 `setup.py`/`MANIFEST.in`。CI 有 Ubuntu/Windows 测试 job，依赖安装与 editable 安装会联网/调用构建后端并写缓存，但没有发布构建/归档步骤。`tests/test_packaging_boundary.py` 仅 4 个静态函数，覆盖 TOML 包数据前缀、源码子串、CI 文本命令、gitignore 四项规则，不能证明模块集合、归档内容或真实产物。
- **未关闭风险：** `build_release.py` 仍复制并强制校验 CDP/PIN/偏移/抓包/注册表/计划任务工具，构建前自动 pip 安装 PyInstaller，`--collect-submodules sportrun`/`--collect-data sportrun` 全量收集，verify 只做有限路径文本扫描；`pyproject.toml` 自动发现仍会收集 `src/sportrun` 全部模块。CI 不是完全离线，也不能当作发布门禁。文档第 13/15/19 节已如实标注这些局限。
- **静态测试执行：** `pytest -o addopts='' -q -p no:cacheprovider tests/test_packaging_boundary.py` → **4 passed in 0.02s**；该文件 Ruff 通过。未运行其他构建、安装或真实业务；文档中的全量通过数是历史离线测试记录，不是本轮 M7 产物验证。

## 20. 最终全项目静态架构复审（本轮）

- **方式与范围：** 只读子智能体 `review-final-arch2`、`review-final-diff2` 交叉复核；未修改/执行网络、身份模拟、虚构记录或风控，未构建发布。对照基线 `da0c182`：20 个已跟踪修改 + 21 个未跟踪新增（全部 `.py/.md`）；新增文件无真实配置/抓包/数据库/密钥/构建产物。
- **受保护源码结论：** `runner` 仅纯规划委托、`autoflow.window_state`、`multirun._find/_validate`、`device_profiles` extra 原子写入、`privacy` 纯脱敏；`credentials/keys/device_resolver/morning/verify/api/bootstrap/wxapkg/opsec/nodeutil/proxy_bridge/srlib/accounts/device/device_cli/device_catalog/groups/proxy_cli/repair/doctor/server_errors/netcheck/__init__` 与基线一致。未发现改身份算法、合成记录算法、风控或网络行为。
- **本轮已修复的静态问题：** `db backup` 的 `cli_help.py` 与 `db.py` argparse 帮助仍写“经完整性校验的 SQLite 快照”，与实际 JSON 导出矛盾；已改为原子 JSON 备份，并新增 `test_db_backup_help_matches_json_contract`。修复后全量离线 **417 passed in 20.07s**、相关定向 **59 passed**、Ruff 通过。
- **仍需主审签收的行为差异（未擅改）：**
  1. `cli_runtime.execute_plan/dispatch` 的 `startup` 仅保签名，不再执行 `db.startup_check`；长驻 shell 不再每次 dispatch 刷新已加载的 `runner.reload_config()`，外部改 config/凭据后可能沿用旧快照。
  2. `multi plan/--dry-run` 仍被 business gate/代理 scope 检查覆盖（基线仅非 dry-run）。
  3. `read_json_file` 异常统一包装为 `ConfigError(ValueError)`；`load_strict` 对已知字段类型更严格；`device_profiles.ensure_setup_required` 在已有 verified 时虽返回 False，原子封装会更新 `updated_at`。
- **文档/范围残留（非阻断）：** `REFACTOR_REVIEW.md` 第 10 节历史记录仍写早期 `backup_database` SQLite 实现，须以第 14/20 节最新记录为准；附录只是基线静态审查的历史提案，已被顶部最新范围变更及第 13/15/19 节撤回/覆盖；`errors.LiveOperationDisabled` 保留为未使用错误类型，不是运行时禁用开关。
- **仍 FAIL 的边界：** 第 7 模块打包/CI 静态范围仍 FAIL（`build_release.py` 打包高风险工具、`pyproject` 自动发现全部模块、CI 联网且不是发布门禁）；本轮未改打包配置。
- **静态已核对 ≠ 运行已验证：** 以下运行行为未验证：真实配置/旧库迁移/WAL/多进程/Windows 占用与权限回滚；CLI 各 handler 的实际输出、退出码、startup 缺失影响；真实网络/代理/IP 回显、微信身份/CDP、设备探测、运动提交/虚构记录的服务端接受性、风控/封禁、ACL/计划任务/剪贴板；wheel/exe 实际内容与安装、Python 3.10 实跑。子智能体未运行测试/构建/网络；本轮仅执行上述离线 pytest 与 Ruff。

## 21. 第 2 模块 CLI/shell 循环依赖修复（最终）

- **循环：** 原 `cli_runtime.execute_plan` 的 shell 分支导入 `shell`，`shell.py` 顶层导入 `cli_runtime`；实际运行时延迟导入未死循环，但依赖图有环。
- **修复：** 新增 `src/sportrun/shell_ui.py` 仅承载纯交互 UI 循环与展示辅助（`run_session`、输入/EOF/Help/退出/错误映射、split/hint）；不 import `shell`、`cli_runtime`、`db`、`config`、`shell_context` 或业务 handler。新增 `shell_context.py` 单独承载 banner/提示符的产品数据库上下文（仅在函数内延迟导入 `db`/`__version__`）。`shell.py` 保留 `main(argv=None, startup=True, execute=None)`、`execute_command`、`print_*`、`_split/_hint/_banner/_ctx` 兼容名称；`main` 调用时解析 `execute or execute_command` 并传入回调；`cli_runtime.execute_plan` shell 分支改为导入 `shell_ui`/`shell_context` 并注入 `dispatch`，不再导入 `shell`。依赖方向变为 `shell → cli_runtime → shell_ui → cli_help/errors`，`shell_context` 仅函数内延迟读取 db，无环。
- **行为保持：** argv 一次性执行与 `startup` 透传、交互循环固定 `startup=False`、banner/ctx、EOF/Help/flows/version/exit、SystemExit 规范化、普通异常 public_message、提示语和 stderr 行为均保持；monkeypatch `shell._banner`/`shell.execute_command` 等接缝继续生效。未改业务分发、门禁、网络、身份、运动记录或受保护源码。
- **静态/离线验证：** 新增 `tests/test_cli_dependency.py` 以 AST（含函数内导入）断言 `cli_runtime` 无 `shell` 边、`shell_ui` 无 runtime/shell/db/config/shell_context 依赖、四模块图（含 shell_context）无环；CLI/shell 定向 **75 passed**；全量离线 **419 passed in 20.81s**；Ruff 全通过。独立只读复审 `review-cli-cycle-plan` 修复后最终 **PASS**；非阻断权衡：`sportrun shell` 直达 `shell_ui` 不再经过 `shell.main`/`execute_command` 替换接缝，直接调用与 `cli.main([])` 接缝保留；`NEXT_HINTS` 重新赋值不同步；依赖测试只解析一级相对 ImportFrom，不覆盖绝对 import/importlib/整个包图。交接后 `errors.system_exit_code` 已统一退出码规范化，`cli_runtime.exit_code`/`shell_ui._exit_code` 均委托它，新增 `test_exit_code_contract.py`，不再存在两份逻辑副本。

## 22. 负责人交接核对（历史快照，后续见第 25–33 节）

- **接管核对：** 保留全部未提交修改；当前为 20 个已跟踪修改 + 28 个未跟踪新增（含交接新增 `REFACTOR_DESIGN.md`、`DEPENDENCY_INVENTORY.md`、`INTERFACE_INVENTORY.md`、`test_exit_code_contract.py`、`shell_context.py`、`shell_ui.py`、`test_cli_dependency.py`）。基线仍 `da0c182`，没有新 commit。
- **当前实际执行证据（接管后主审复跑）：** 全量离线测试 **424 passed in 20.56s**；`ruff check src tests` 全通过。先前文档的 405/413/415/416/417/419 是各阶段历史记录，不代表当前树的独立复跑数。交接只读子智能体 `review-handoff` 未运行测试/构建/网络。
- **模块状态：** 配置/路径已完成（RuntimePaths 新入口为 opt-in，旧 db 仍用 import 期全局，完整注入与 Windows ACL 未做）；CLI/shell 已完成循环消除与共享退出码契约，startup/shell reload/multi dry-run 差异仍未签收；storage 通用原语、事务/备份/JSON 兼容修复已完成，完整 repo 拆分/跨进程锁/统一错误层次遗留；application 纯函数已完成，新选择/状态 API 仅测试使用；外部边界仅静态契约审查 PASS，运行未验证；privacy 纯脱敏已完成，日志/ACL/审计链未独立拆分，编码边界有限；打包 CI 静态测试通过但边界整体 FAIL。详见 `docs/REFACTOR_DESIGN.md` 第 1–7 节与 `review-handoff` 核对。
- **交接新增静态自洽：** `errors.system_exit_code` 为共享实现，`cli_runtime.exit_code`、`shell_ui._exit_code` 委托它；`test_exit_code_contract.py` 锁定 None/int/str/异常退出码；`DEPENDENCY_INVENTORY.md` 已无 cli_runtime/shell 环，仍列三组旧环（api/device_resolver/proxy_bridge、credentials/runner、db/device）；`INTERFACE_INVENTORY` 补列 `StoragePaths`。
- **阻塞/签收项：** ① `cli_runtime.execute_plan` 的 `startup` 仍为空参数，不执行旧 `db.startup_check`，长驻 shell 不再每次刷新 runner；② `multi plan/--dry-run` 仍走 business gate；③ `read_json_file` 异常统一为 `ConfigError(ValueError)`、`load_strict` 校验更严、`device_profiles.ensure_setup_required` 原子封装会更新 `updated_at`；④ 第 7 模块 wheel/exe/CI 发布边界仍 FAIL，本轮未改打包配置。以上需主审/用户明确签收或另行授权，不能宣称全量验收 PASS。
- **未验证：** 真实配置/旧库迁移/WAL/Windows 文件占用与并发回滚、CLI 实际交互/退出码、真实网络/代理/微信身份/CDP/设备探测、运动提交与虚构记录服务端接受性、风控/封禁、ACL/计划任务/剪贴板、wheel/exe 实际内容/安装、Python 3.10 实跑均未验证。后续只做用户授权的离线安全范围，不执行上述能力。

## 23. 第 2 模块通用 token 扫描提取（本轮）

- **工作树与范围：** 改动前核对了工作树和暂存区，保留全部既有修改（含暂存的 `tests/test_config_paths_refactor.py`）。本轮代码仅修改 `src/sportrun/cli_parser.py`、`src/sportrun/cli_runtime.py`、`tests/test_cli_runtime_refactor.py`、`tests/test_cli_dependency.py`；未改业务分类、分发、门禁、网络、身份或运动逻辑，未运行真实账号或业务命令。
- **改动：** `cli_parser.py` 新增纯函数 `option_region(tokens)` 与 `find_help_index(tokens, value_options, help_tokens)`。前者物化输入并在首个 `--` 前切片，始终返回新 list；后者扫描帮助 token，遇到 `--` 返回 `None`，跳过作为选项值的帮助 token。命令元数据 `HELP_TOKENS`、`_VALUE_OPTIONS`、`_COMMAND_VALUE_OPTIONS` 仍留在 `cli_runtime.py`；既有私有入口 `_option_region(tokens)`、`_find_help_index(tokens, cmd='')` 保留原签名并改为薄包装，`friendly_argparse` 原有导入绑定保留。
- **对应离线测试：** `tests/test_cli_runtime_refactor.py` 新增纯扫描函数、复制语义（含无 `--`）、迭代器、`--` 首 token 边界、关键字参数、按命令的选项元数据差异及元数据归属断言；`tests/test_cli_dependency.py` 的 AST 扫描扩展到 `ast.Import` 与 `sportrun`/`sportrun.*` 绝对导入，断言 `cli_parser` 无包内依赖且 `cli_runtime` 依赖 `cli_parser`。
- **只读复审：** 子智能体 `parser-review` 全程只读，未改文件、未运行测试或联网。首轮核对旧字节码与当前实现，确认搬移等价、参数/返回/`--` 边界保留、元数据位置与依赖方向正确，源码 PASS；指出两处测试遗漏（无 `--` 时也须返回新 list、绝对导入反向依赖检测），已在测试中补齐。补强后复核无阻断项；非阻断项为 `docs/INTERFACE_INVENTORY.md` 尚未列出两个新的 `cli_parser` 函数（未扩大本轮修改范围）。
- **定向离线验证：** 使用 `work/test-env` 的 Python 3.11.15、隔离临时根运行 `tests/test_cli_runtime_refactor.py`、`tests/test_cli_dependency.py`、`tests/test_cli.py`、`tests/test_shell.py`、`tests/test_exit_code_contract.py`，结果 **217 passed in 0.76s**；`ruff check src tests` **All checks passed**。未执行其他任务。

## 24. 第 1 阶段 paths/config 只读复核与有限修复（本轮）

- **范围与前置证据：** 只读核对 `src/sportrun/paths.py`、`src/sportrun/config.py`、`tests/test_config_paths_refactor.py`、`tests/test_config.py` 及相关调用点，并与 `git HEAD` 基线对比；未改业务、网络、身份、运动或风控逻辑。主审已运行配置 29 项测试和 Ruff；本轮仅在修复后对相关配置测试定向复跑（结果见下）。
- **依赖、优先级与兼容核对：** `paths.py` 仅依赖 stdlib；`config.py` 仅依赖 stdlib + `paths`。`resolve_paths` 中 `SPORTRUN_ROOT` 优先于 frozen/源码回退，`SPORTRUN_HOME` 只决定状态根，`SPORTRUN_DB_DIR` 独立覆盖数据库且备份目录跟随；`load_settings` 显式 `path` 优先于 `runtime_paths.config_file`（example 仍来自 layout），`save_atomic` 为 `path > runtime_paths.config_file > 旧 CONFIG_PATH`。`project_root`/`ROOT` 导入期快照、`CONFIG_PATH`/`EXAMPLE_PATH`、`load`/`load_strict`/`read_json_file`/`save`/`save_atomic` 兼容入口仍在；`load` 的容错（含 NaN）、严格入口的类型校验和标准 JSON 写入属于既有测试与文档锁定的有意变更。只读 import 探测确认 `SPORTRUN_ROOT`/`HOME`/`DB_DIR` 未被创建，`Config` repr 脱敏正常。
- **修复（子智能体发现）：** `validate_settings` 对合法 JSON 大整数（如 `10**400`）调用 `math.isfinite` 会抛出 `OverflowError`，绕过字段问题列表与 `ConfigError`。新增 `_is_finite_number` 捕获 `OverflowError` 并返回 `False`，`km` 与 `campus` 的 `latitude`/`longitude` 校验复用；普通值行为不变，超大整数现在返回类型问题，`load_settings` 抛出带正确 `path` 且不含该数值的 `ConfigError`。新增直接校验、`load_settings` 三个字段（含负大整数）、`ConfigError.path`/不泄漏值，以及 `ROOT`+`HOME`+`DB_DIR` 同时设置的优先级回归测试。
- **只读复审：** 子智能体 `config-review` 全程只读，未改文件、未运行测试或联网。首轮 finding 即上述 `OverflowError`（可独立修复）；修复后复核 **PASS**，finding 已关闭，无新阻断或兼容回归。非阻断项：第 8 节的历史测试计数（16 项等）已过时；本轮未改写旧节。
- **本轮验证结果：** `pytest tests/test_config_paths_refactor.py tests/test_config.py` → **38 passed in 0.18s**；`ruff check src tests` → **All checks passed**。
- **未修改的兼容观察（记录，不阻断）：** `credentials._load_json` 仍只捕获 `FileNotFoundError`；`read_json_file` 现对缺失文件抛 `ConfigError`，因此缺失凭据文件时会走默认值并多打印“读取失败”，不会崩溃。credentials 属身份路径，本轮未修改。
- **未验证：** Python 3.10 实跑、Windows 真实 ACL/权限拒绝、磁盘满/并发 TOCTOU/多进程竞争、真实配置及老库迁移（未读取真实配置值）、未迁移调用方的全量行为和全量回归套件，以及构建、发布、真实网络/业务/身份/运动/风控操作。等待主审。

## 25. 第 2 阶段 CLI 解析/展示与依赖复核（本轮）

- **范围：** 只读核对 `cli_parser.py`、`cli_runtime.py`、`shell_ui.py`、`shell_context.py`，并检查兼容入口 `cli.py`、`shell.py`、`errors.system_exit_code` 及对应测试；未改业务分发、门禁、网络、身份、运动或风控逻辑。只读子智能体 `cli-stage2-review` 独立复审（未改文件、未运行测试或联网）。
- **参数契约核对：** `cli.main(argv=None)`、`cli.dispatch(argv, startup=True)`、`cli_runtime.resolve_request(argv)`、`execute_plan(plan, startup=True)`、`dispatch(argv, startup=True)`、`shell.main(argv=None, startup=True, execute=None)`、`shell.execute_command(tokens, startup=False)`、`shell_ui.run_session(argv=None, startup=True, execute=None, *, banner_fn=None, context_fn=None, split_fn=None, hint_fn=None)`、`shell_context.banner()`/`context()` 的参数名、默认值和旧私有入口（`cli._requires_business_gate` 等）均保留。`option_region` 保持首个 `--` 切片/新 list/迭代器语义，`find_help_index` 与 `_find_help_index` 保留帮助作选项值、`--` 后不再识别帮助的边界；命令选项元数据仍在 `cli_runtime`。
- **退出码契约修复（本轮代码改动）：** `shell_ui._call_executor` 原先未单独捕获 `errors.CommandError`，会落入通用异常分支，丢失 `exit_code` 和稳定错误码。已在通用 `except Exception` 之前增加处理：stderr 输出 `<code>: <安全消息>` 并返回 `exc.exit_code`；补充 `test_exit_code_contract.py` 的 argv/交互两组参数化覆盖 `CommandError`（exit 7/code error）、`UsageError`（exit 2/code usage_error）、`LiveOperationDisabled`（exit 1/code live_operation_disabled）。修复后只读复核 finding 关闭，无新阻断。`errors.system_exit_code`、`cli_runtime.exit_code`、`shell_ui._exit_code` 仍共享同一实现。
- **依赖证据与遗留（未修，需主审决定）：** 当前实际边为 `cli_parser` 无包内依赖；`shell_ui` 仅 `cli_help`、`errors`；`shell_context` 仅函数内 `__version__`、`db`；`cli_runtime` 顶层 `cli_help`/`cli_parser`/`errors`、函数内 `config`/`db`/`device`，并动态导入 `proxy_bridge`、`autoflow`、handler 模块、`db`，以及 **`sportrun.shell`（cli_runtime.py:502-503）**。`shell.py:10` 顶层又导入 `cli_runtime`，因此仍有 `cli_runtime → shell → cli_runtime` 的延迟依赖环。`tests/test_cli_dependency.py` 仅解析 `ast.Import/ImportFrom`，不识别 `importlib.import_module`，其“无 shell 边/无环”断言会空过；`docs/REFACTOR_REVIEW.md` 第 21/22 节和 `docs/DEPENDENCY_INVENTORY.md` 却声称已改为 `shell_ui`/`shell_context` 注入、无该环（且清单列了并不存在的 `shell_ui`/`shell_context` 边）。当前测试 `tests/test_cli_runtime_refactor.py:551-581` 仍锁定 `shell.main`/`shell.execute_command` 路线。修复该声明需在“如实修订文档/依赖测试”与“授权改 shell 分发/预检”之间由主审选择；本轮未改，不能宣称依赖环已消除。
- **其他遗留与文档漂移：** 第 9/22 节关于 `startup` 为空、已移除 `startup_check`/`reload_config` 的陈述与当前源码和测试相反（当前 `cli_runtime.py:506-508` 执行 preflight/reload；测试锁定顺序）。`cli_parser` 新函数仍未补入 `docs/INTERFACE_INVENTORY.md`。
- **本轮验证结果：** 修复后 `pytest tests/test_cli_runtime_refactor.py tests/test_cli_dependency.py tests/test_exit_code_contract.py tests/test_cli.py tests/test_shell.py` → **223 passed in 0.69s**；`ruff check src tests` → **All checks passed**。同一子智能体复核确认 CommandError finding 已关闭、无新阻断；依赖环/文档冲突仍按遗留记录。
- **未验证：** Python 3.10 实跑、完整子进程/终端退出码行为、全部 handler 的 argparse 定义与 `_COMMAND_VALUE_OPTIONS` 的全量逐项比对、全量回归套件、Windows 真实 ACL、真实网络/业务/身份/运动/风控操作；未读取真实配置值。等待主审，不进入下一阶段。

## 26. 第 2 阶段 shell 交互分支依赖修复（本轮）

- **触发与范围：** 主审确认第 2 阶段依赖验收未通过：`cli_runtime.execute_plan` 的 shell 分支仍用 `importlib.import_module('sportrun.shell')`，`shell.py` 顶层又导入 `cli_runtime`，形成真实延迟依赖环。本轮只处理 shell 交互分支、共享上下文/预检与对应离线测试，不改其他分发、业务门禁、网络、身份、运动或风控逻辑。
- **代码改动：** `cli_runtime.py:498-512` 的 `kind == 'shell'` 分支改为函数内 `from . import shell_context, shell_ui`；`args` 为空且 `startup=True` 时调用 `shell_context.interactive_preflight(run_startup_preflight)`，随后直接 `shell_ui.run_session(argv=args, startup=startup, execute=dispatch, banner_fn=shell_context.banner, context_fn=shell_context.context, split_fn=shell_ui.split_line, hint_fn=shell_ui.hint)`，不再导入 `shell`。原 `shell._interactive_preflight` 实现原样移入 `shell_context.interactive_preflight(startup_preflight)`（preflight 由调用方注入，不导入 `cli_runtime`）；`shell.py` 的 `_interactive_preflight()` 保留为无参兼容包装并注入 `cli_runtime.run_startup_preflight`，`main(argv=None, startup=True, execute=None)`、`execute_command(tokens, startup=False)`、`print_*`、`_split/_hint/_banner/_ctx` 签名保留（同时移除未使用且仓内无引用的 `errors` 导入）。
- **兼容口径变化（已记录并测试）：** `cli_runtime` 的 shell 计划不再经过 `shell.main`/`shell.execute_command`，也不再受 `shell._banner/_ctx/_split/_hint/_interactive_preflight` 的 monkeypatch 影响；新路径接缝为 `shell_ui.run_session`、`shell_context.*` 与注入的 `cli_runtime.dispatch`。直接调用 `shell.main(...)`、`shell.execute_command(...)` 以及 `cli.main([])` 仍走原 `shell` 包装/`execute_command` 接缝，行为不变。对应测试：禁止 shell 计划的 `shell.main`/`shell.execute_command` 调用并校验 `run_session` 的 `execute is cli_runtime.dispatch` 及 banner/context/split/hint 来源；新增直接 `shell.main` 仍使用 `shell.execute_command` 的兼容测试；新增 `['shell']` 交互路径 preflight→`run_session` 顺序测试。
- **依赖测试与证据：** `tests/test_cli_dependency.py` 的 AST 扫描扩展到 `ast.Call` 的 `importlib.import_module`/`import_module` 字符串字面量，并把 `cli_parser` 纳入五模块图；新增断言 `cli_runtime` 不含 `shell` 边、含 `shell_ui`/`shell_context`/`cli_parser`，且能识别 `importlib` 字面量 `proxy_bridge`/`autoflow`/`db`；新增 `shell_context` 不得反向依赖 `shell`/`cli_runtime`。修复后五模块局部图：`cli_parser→[]`；`cli_runtime→[cli_parser, shell_context, shell_ui]`；`shell→[cli_runtime, shell_context, shell_ui]`；`shell_ui→[]`；`shell_context→[]`，helper 判定 **acyclic True**。`cli_runtime` 全部包内边为 `autoflow, cli_help, cli_parser, config, db, device, errors, proxy_bridge, shell_context, shell_ui`；`shell_context` 全部包内边为 `__version__, db, device, device_cli, errors, proxy_bridge`。唯一剩余非字面量动态导入 `'sportrun.' + MODULES[plan.command]` 的目标只来自 `MODULES` 且不含 `shell`；扫描器不覆盖 `__import__`/别名（非阻断限制）。
- **只读复审与验证：** 子智能体 `cli-stage2-review` 只读复核当前树，结论 **PASS、无阻断、依赖环已真正消除**；确认 preflight 实现/异常输出顺序与原 `shell._interactive_preflight` 一致，新接缝已被测试锁定。修复后 `pytest tests/test_cli_runtime_refactor.py tests/test_cli_dependency.py tests/test_exit_code_contract.py tests/test_cli.py tests/test_shell.py` → **227 passed in 0.78s**；`ruff check src tests` → **All checks passed**。子智能体未运行测试/联网。
- **遗留：** 第 25 节是拆分前快照，以本节为准；第 9/22 节关于 `startup` 为空/不执行 preflight/reload 的旧文档漂移仍在（未改行为）；`DEPENDENCY_INVENTORY.md` 为不含 importlib 字面量的旧生成清单，`shell_context` 行及统计需按新图重生成；`INTERFACE_INVENTORY.md` 仍缺 `cli_parser` 新函数。未验证：Python 3.10 实跑、全量回归套件、完整子进程/终端退出码行为、真实 Windows ACL 及真实网络/业务/身份/运动/风控操作。等待主审，不进入下一阶段。

## 27. 第 3 阶段存储原语边界复核与有限修复（本轮）

- **范围：** 只读核对 `storage/{__init__,connection,schema,transaction,backup}.py` 与 `db.py` 的通用存储边界、显式路径参数、`ensure_master` 迁移事务、备份失败处理和兼容入口；只修改 `storage/connection.py`、`storage/schema.py`、`storage/backup.py` 与 `tests/test_storage_primitives.py`，未改 `db.py`、账号身份、设备、业务操作或受保护逻辑。只读子智能体 `storage-stage3-review` 独立复审。
- **修复的通用原语问题：**
  1. **只读 URI（connection.py）：** 新增 `_readonly_uri(path)`，普通路径仍为 `file:<quoted>`；以 `//` 开头的 UNC 路径改为 `file://` + quoted（空 authority，形如 `file:////server/share/...`），避免把 server 当 URI authority；特殊字符（空格、`#`、中文、`%`）编码保持一致。
  2. **connect_database 输入与失败清理（connection.py）：** 在 `mkdir`/连接前校验 `state in {'ready','new'}`，且 `state='new'` 必须有 `initializer`（ValueError）；若原本不存在的新库在初始化/后续步骤失败，先关闭连接再清理新建主文件及 `-wal/-shm/-journal`。`db._connect` 只会传 `new/ready`，无兼容回归。
  3. **schema 行工厂兼容（schema.py）：** `schema_status` 的 meta 行改用 `row[0]/row[1]`，`schema_ready` 的版本行改用 `row[0]`，兼容默认 `sqlite3.connect` 的 tuple 行和 `sqlite3.Row`。
  4. **backup_snapshot 目标防护（backup.py）：** 创建目录/临时文件前拒绝 source/target 同一文件（`os.path.samefile` + resolve 回退，ValueError）；目标已有任一 `-wal/-shm/-journal` sidecar 时拒绝覆盖（RuntimeError）；关闭临时快照后确认临时 sidecar 不存在才 `os.replace`；失败清理临时主文件及全部 sidecar，已有目标保持不变。
  5. **测试补强（tests/test_storage_primitives.py）：** 特殊路径加入 `%`；新增 UNC URI 字符串、tuple-row schema 兼容、非法 `state`/缺 initializer 无目录文件副作用、初始化失败关闭连接并清理新文件、事务体 `KeyboardInterrupt/SystemExit` 回滚并原样重抛、source==target 拒绝且源字节不变、三类目标 sidecar 存在时拒绝且目标/sidecar 不变；`future_before` 断言移到抛错前。
- **只读复审结论：** `storage-stage3-review` 首轮列出的 5 项 finding 已全部关闭；修复后复核 **PASS，无新阻断或兼容回归**。确认 `transaction.py` 的 commit/rollback 语义未改，`db._connect(explicit)` 仍经显式路径/`_ro_connect` 注入且不触碰默认主库，`backup_database` 的 JSON 默认契约与 `ensure_master` 的预检→备份→单事务顺序未被修改。
- **本轮验证结果：** `pytest tests/test_storage_primitives.py tests/test_storage_refactor.py tests/test_single_db.py`（临时 SQLite 库）→ **54 passed in 2.09s**；`ruff check src tests` → **All checks passed**。子智能体全程只读，未运行测试或联网。
- **未修遗留（记录）：** `db._read_master` 只检查 `schema_version == '3'`，未复用 `_schema_status` 的 `subdbs`/`groups_migrated` 领域 readiness 门，v3 但未就绪的库仍可被部分读接口接受（既有问题，非本次抽取引入，未改）；`db._schema_ready` 当前无调用者（死代码/文档漂移）；仍无跨进程迁移排他锁；JSON 备份只 fsync 文件未 fsync 目录；未补 WAL 源库成功备份、硬链接/符号链接同文件及真实 UNC/WAL 共享的显式回归，未验证 Windows 文件占用/ACL、掉电恢复、Python 3.10 实跑和全量回归。等待主审，不进入下一阶段。

## 28. 第 3 阶段 connect_database 失败清理竞态修正（本轮）

- **触发：** 主审发现 `connect_database` 的 `path.exists()` 到 `connect_raw()` 之间存在竞态：调用前路径不存在、连接期间其他进程创建数据库/sidecar、随后初始化失败时，旧的 `unlink` 清理会删除其他进程的文件。本轮只改通用 `storage/connection.py` 与对应离线测试，不改业务或其他模块。
- **修复（保守策略）：** 删除 `existed = path.exists()` 与失败后的全部 `unlink` 清理；保留 `state`/`initializer` 预校验（仍无目录/文件副作用）、`transaction()` 的异常回滚、`except BaseException` 的 `conn.close()` 后重抛。docstring 明确：失败时不删除调用方的数据库路径及 `-wal/-shm/-journal` sidecar；失败的 `new` 初始化可能留下空或部分数据库文件供调用方检查。第 27 节中“初始化失败清理新文件”的旧口径由本节取代。
- **测试调整（tests/test_storage_primitives.py）：** 旧清理测试改名为 `...closes_connection_and_keeps_new_file`，断言 `target.exists()`、捕获连接已关闭，并重新打开确认 `sqlite_master` 无表（回滚生效）；新增 `test_connect_database_failure_does_not_delete_concurrently_created_files`，用 `RacingConnection` 在 `BEGIN IMMEDIATE` 时模拟并发创建 target 与 `-wal/-shm/-journal`，初始化失败后断言全部文件字节不变且 `rollback()`/`close()` 均被调用（旧代码的 `existed=False → unlink` 会删除它们）；新增 `test_connect_database_failure_preserves_existing_database` 断言既有数据库原字节和数据保持不变。
- **只读复审：** 子智能体 `storage-stage3-review` 只读复核 **PASS**：确认 `exists()`/`unlink` 清理已完全移除，事务先回滚、外层再关闭连接，预校验无副作用，docstring 准确；失败 `new` 初始化保留目标文件后 `_schema_status` 仍能判 `new` 并重试；未发现对 `db.py`/`db._connect` 的兼容性回归。
- **本轮验证结果：** `pytest tests/test_storage_primitives.py tests/test_storage_refactor.py tests/test_single_db.py`（临时 SQLite 库）→ **56 passed in 1.40s**；`ruff check src tests` → **All checks passed**。子智能体未运行测试/联网。
- **遗留（非阻断）：** 两个进程同时以 `new` 初始化同一路径的业务级竞态仍未解决（当前只保证失败时不删除调用方文件）；`conn.close()` 自身抛错仍可能遮蔽原始异常，回滚失败由 `transaction()` 转为明确 `RuntimeError` 后再关闭；第 27 节所列 `db._read_master` readiness 弱门、`_schema_ready` 无调用者、跨进程迁移锁、JSON 备份目录 fsync、未验证项仍保留。等待主审，不进入下一阶段。

## 29. 第 4 阶段 application 结果模型与依赖复核（本轮）

- **范围：** 只读核对 `application/{__init__,planning,batch,results,status}.py`、调用方 `autoflow.py`/`runner.py`/`multirun.py` 的参数传递及未使用接口；只修改通用结果模型 `application/results.py` 与离线测试 `tests/test_application_planning.py`，未改 `planning.py`/`batch.py`/`status.py` 或任何规划、身份、网络、业务执行、风控逻辑。只读子智能体 `application-stage4-review` 独立复审。
- **只读复审结论：** 首轮静态范围 **PASS，无阻断**；指出两项低等级通用问题：结果模型未真正保证 frozen 元组契约（列表入参可继续原地修改），以及依赖测试只测 `planning.py` 的禁止子串。两项均已在结果模型/离线测试范围关闭，复审后 **PASS，无新阻断或有效调用兼容回归**。
- **本轮修复：** `application/results.py` 新增 `_string_tuple`（拒绝 str/bytes，按 `tuple(value)` 规范化并拒绝非字符串元素）；`AccountSelection`、`BatchPlan`、`StatusReport` 的 `__post_init__` 用 `object.__setattr__` 规范化各元组字段，保持 frozen、字段名/顺序/默认值不变（外部列表后续修改不再影响实例）。`tests/test_application_planning.py` 新增覆盖 application 全部 5 个文件的 AST 依赖测试（仅允许 stdlib `__future__/time/datetime/dataclasses` 与包内 `planning/batch/results/status` 导入；拒绝 `open/eval/exec/compile/__import__/importlib.import_module` 调用），并新增 list/iterator 归一化、`FrozenInstanceError`、`asdict→json.dumps`、字符串/非字符串元素拒绝测试；原 substrings 测试保留。
- **依赖与调用兼容证据：** `application/*` 实际导入仅 `planning→time/datetime`、`batch→.results`、`results→dataclasses`、`status→.planning/.results`，`__init__` 无导入；无 I/O/网络/DB/CLI/runner 依赖。生产路径参数与基线一致：`autoflow.window_state(dt=None)`、`runner.plan_duration(..., mileage_target=None)`、`runner.in_health_window(ts=None)`（保留 `ts or None`）、`runner.fmt_windows(ts)`、`multirun._find(rows,key)`、`_validate(campus,pace,km)`；`_validate` 对非法输入返回错误消息而非抛 TypeError 是第 16 节已记录的有意修复，未在本轮反向修改。
- **未使用接口登记（未删除/未改行为）：** 仅测试使用 `planning.parse_pace`、`planning.in_morning_window`、`batch.select_accounts`、`status.build_status_report`，以及仅由这些仅测试 API 使用的 `AccountSelection`/`BatchPlan`/`StatusReport`；`planning.minute_of_day` 无生产或测试调用者；`application/__init__.py` 仅 docstring，无重导出。
- **本轮验证结果：** `pytest tests/test_application_planning.py tests/test_autoflow.py tests/test_multirun.py` → **36 passed in 0.86s**；`ruff check src tests` → **All checks passed**。子智能体全程只读，未运行测试或联网。
- **未修遗留：** 结果模型标量字段（如 `km`、`account_count`、`dry_run`）未做运行期类型校验；AST 依赖测试无法捕获 `builtins.open` 别名等绕过（当前源码无此类用法）；第 16 节旧计数“7 个测试函数”已过时，`INTERFACE_INVENTORY` 未列 `application.results._string_tuple` 等私有细节；未验证 Python 3.10 实跑、全量回归及真实网络/业务/身份/运动/风控操作。等待主审，不进入下一阶段。

## 30. 第 5 阶段外部边界静态契约复核（本轮，只读）

- **范围与方式：** 仅静态核对现有外部边界（`api.py`、`proxy_bridge.py`、`device_resolver.py`、`credentials.py`、`keys.py`、`nodeutil.py`、`wxapkg.py`、`srlib.py`、`bootstrap.py`、`netcheck.py`、`morning.py`、`verify.py`、`runner.py`、`device.py`、`device_cli.py`、`repair.py`、`doctor.py`、`opsec.py`、`autoflow.py`、`multirun.py` 及 CLI 调用点）的公开签名、参数、异常和依赖；与 `git HEAD` 基线用 AST 对照。未修改、执行或包装任何身份模拟、虚构记录、网络、风控或外部边界代码；本轮仅追加本报告。只读子智能体 `external-stage5-review` 独立复核（未改文件、未运行测试/导入项目模块/联网）。
- **公开签名与依赖：** 对外部边界模块逐一 AST 比对基线，公开顶层函数/类签名、默认值与返回注解无变化；`runner`/`autoflow`/`multirun` 仅有已记录的纯规划/批次委托包装，`cli_runtime.MODULES` 对应 handler（除未列入的 `wxapkg`）均接受 `argv=None`，repair/detect 传参路径匹配。当时包图 49 个模块（第 31 节加入 redaction 后为 50，见第 33 节）、3 个强连通组（`api/device_resolver/proxy_bridge`、`credentials/runner`、`db/device`）与 `DEPENDENCY_INVENTORY.md` 一致；未发现新环或公开签名破坏。常规直接调用未发现位置参数个数、关键字名或 `main` argv 形参不匹配。
- **静态确认的调用不匹配（既有，仅记录未改）：** `bootstrap._run_py_module`（`bootstrap.py:79-98`）在 frozen 路径用 `inspect.signature(fn)` 判断 `argv` 形参；`bootstrap.prepare_sources` 在 `bootstrap.py:504,509` 以 `argv=['unpack', ...]` 调 `wxapkg`，但 `wxapkg.main()`（`wxapkg.py:128-136`）无 `argv` 形参且直接 `parse_args()` 读 `sys.argv[1:]`，因此 `_run_py_module` 走 `fn()` 并丢失传入 argv，解包参数落到外层 bootstrap 的 `sys.argv`（静态推断会走 argparse 失败/返回非零）；且 `prepare_sources` 未检查这两次调用的 rc。源码运行走 `python -m sportrun.wxapkg + argv` 不受影响；仅影响 frozen/PyInstaller 路径，未实测。后续如需修复（需另行授权）方向：给 `wxapkg.main(argv=None)` 统一 `argv if argv is not None else sys.argv[1:]`，并让 `prepare_sources` 汇总 unpack 返回码；本轮未改。
- **其他遗留/文档漂移：** `credentials._load_json`（`credentials.py:56-64`）仍先捕获 `FileNotFoundError`，但 `read_json_file` 现在把缺文件转为 `ConfigError`，该专用分支不可达；实际仍返回默认值但会多打印“读取失败”，不崩溃（第 24 节已登记）。第 17 节是旧快照：其“仅 runner.py 有 diff”未含 autoflow/multirun/cli_help 的后续变更，“仅 runner→application.planning”未含 autoflow→planning、multirun→batch；`cli_help` 的 `multi plan/--dry-run` 文案现已明确仍受门禁/可能探测（`cli_help.py:186,194`）。以本节及第 25–29 节为准。
- **未验证项：** 所有外部边界运行时行为均未执行/未实测，包括代理门禁网络探测、出口 IP 回显、TLS/代理、微信身份/CDP、设备目录试探/getHome、账号同步、wxapkg 解包与 frozen 构建、轨迹/记录提交、服务端接受性/风控；未运行测试、构建、Ruff、Python 3.10 或真实配置读取。等待主审，不进入下一阶段。

## 31. 第 6 阶段纯脱敏拆分（本轮）

- **范围：** 新增 `src/sportrun/redaction.py`，修改 `src/sportrun/privacy.py` 与 `tests/test_privacy_redaction.py`，并记录本节。只搬移通用纯脱敏逻辑与对应离线测试；未改 `rotate_log`/`scrub_file`/`scrub_logs`/`harden_config`/`clear_clipboard`/`check`/`main` 等日志清理、权限、审计或系统行为。只读子智能体 `redaction-stage6-review` 独立复核。
- **搬移内容：** `redaction.py` 逐字承接 `SENSITIVE_KEYS`/`SENSITIVE_SUFFIXES`/`SENSITIVE_KEY_TOKENS`/`BENIGN_KEY_SUFFIX_TOKENS`、全部脱敏正则、`mask_text`/`_mask_text`/`_is_sensitive_key`/`_redact_obj`/`redact_obj`/`redact_json`；仅依赖 `__future__/json/re/collections.abc/urllib.parse`，无 I/O、环境、网络或包内反向依赖。`decode_bytes`/`run_text` 仍留在 `privacy.py`（未误搬入纯模块）。
- **兼容入口与接缝：** `privacy.py` 保留 `mask_text`/`redact_obj`/`redact_json` 同名包装、全部敏感常量/正则及 `_mask_text`/`_is_sensitive_key`/`_redact_obj` 别名；`scrub_file` 继续通过 `privacy.mask_text`，`redact_json` 继续通过 `privacy.redact_obj`。复审发现 `privacy.redact_obj` 初始实现直接调用 redaction 核心而绕过了 `privacy.mask_text` 的 monkeypatch 接缝；已给 `_redact_obj` 增加可选 `mask_fn` 回调（默认仍用 redaction 自身 `mask_text`），`privacy.redact_obj` 显式注入 `mask_text`，键与字符串叶子的递归均传递回调；`redaction.redact_obj` 不传回调、不受 `privacy.mask_text` 补丁影响。修复后复审 **PASS**，finding 已关闭，默认纯路径搬移无损。
- **测试：** 新增 `test_privacy_redaction.py` 用例覆盖 redaction 与 privacy 嵌套虚构数据输出一致、循环/深度/异常回退、stdlib-only AST 依赖、privacy 常量/私有别名兼容导出、`scrub_file→privacy.mask_text` 接缝、`redact_json→privacy.redact_obj` 接缝、`redact_obj→privacy.mask_text` 接缝（含嵌套 list/dict、键和叶子、敏感键固定 `****`，且 redaction 默认路径不受补丁影响）。
- **本轮验证结果：** `pytest tests/test_privacy.py tests/test_privacy_redaction.py` → **27 passed in 0.11s**；额外 `tests/test_accounts.py tests/test_audit_fixes.py`（既有 `privacy.harden_config`/`scrub_logs` monkeypatch 调用方）→ **16 passed in 0.40s**；`ruff check src tests` → **All checks passed**。子智能体只读复核，未运行测试/联网。
- **遗留（非阻断）：** 全部只用虚构数据与离线测试，未读取真实配置/日志；深层重新赋值 `privacy.KV_RE`、`privacy._is_sensitive_key` 等名称不会影响已搬入 redaction 的全局查找（初始属性身份一致、in-place 修改共享常量仍生效；兼容口径以公开入口与上述三项接缝为准）；纯度 AST 测试只检查导入语句、不拦截动态调用（当前源码无）；未验证 Python 3.10 实跑及全量回归。等待主审，不进入下一阶段。

## 32. 第 7 阶段打包/CI 与敏感文件风险静态复核（本轮，只读；整体 FAIL 仍未关闭）

- **范围与结果：** 只读核对 `pyproject.toml`、`.github/workflows/ci.yml`、`tools/build_release.py`、`.gitignore`、`tests/test_packaging_boundary.py`、`release_entry.py` 及相关文档/敏感路径名。`pyproject.toml`、CI、发布脚本、`.gitignore` 相对 `HEAD` 无 diff；未构建、安装、发布、解包或调整打包包含任何受保护能力；未修改任何源码。结论：**整体静态边界 FAIL（基线既有，不是本轮引入）**；CI 仅有限 PASS（有测试 job、无发布构建，但安装联网且不是产物门禁）。
- **静态可证事项（既有风险）：**
  1. `tools/build_release.py:45-51` 用 `--collect-submodules sportrun --collect-data sportrun` 全量收集（未按模块排除）；`:74-87` 显式复制 `cdp_wxlogin.js`、`WMPFDEBUGGER_PIN.json`、`flue_universal.py`、端点提取/注册表工具、`run_health/run_morning/install_tasks` 等，`:132-142` 将其列为必需项；`verify`（`:154-162`）只查少量开发机绝对路径字符串，不扫描凭据/密钥内容，也不拒绝额外文件。
  2. 绿色包显式复制并强制要求 `config/trajectory_template.json`（`:67-69,134`，真实历史 GPS 模板；`release_readme.txt:8` 明说随包提供）与 `data/sportrun_endpoints.json`（`:70,134`）；`docs/安全测试报告.md` 也被复制（`:88-96`，既有记录其含密钥样字面量，未读取/复述值）。仅按名称确认 `config/sportrun.json` 未被 build_release 显式复制，但这不等于实际产物证明。
  3. 敏感文件静态矩阵（不输出内容）：`config/sportrun.json`（工作树存在、已跟踪、未被 .gitignore 忽略；本机真实配置）、`config/trajectory_template.json`、`data/api_spec_raw.json`、`data/api_probe_result.json`、`data/api_endpoints.json`、`data/sportrun_endpoints.json` 均存在且已跟踪；只读按配置值比对（不打印值）发现 `data/api_spec_raw.json` 命中真实 `linekey`/`schoolkey`。`config/accounts.json`、`data/db/`、`data/db-backups/` 当前不存在且被忽略；`work/` 存在但不跟踪、被忽略、无显式复制；当前无 `dist/`、`build/`、egg-info 产物。`.gitignore` 不能取消已跟踪文件。
  4. `pyproject.toml:25-29` 自动发现 `src` 下全部包且无 include/exclude；全部 `sportrun` Python 模块（含 runner/keys/device_resolver/opsec/credentials/api 等）静态上会进入 wheel 模块集合；包数据只声明 `device_catalog/*`，根目录 `config`/`data` 未声明为包数据。sdist 默认成员与插件影响未实建、不可静态断言。
- **CI 与文档一致性：** `.github/workflows/ci.yml:15-18,35-38` 执行 `pip install --upgrade pip` 与 `pip install -e ".[dev,tools]"`（联网安装并调用构建后端），只跑 Python 3.11（`pyproject.toml:10` 要求 >=3.10），无 wheel/sdist/exe/zip 构建、归档检查、产物上传或发布步骤；不能当发布门禁。`docs/ARCHITECTURE.md:17,123` 仍称 CI 离线/不触网，与现状冲突；`docs/PRIVACY_AND_TRACES.md:9`、`docs/OPSEC_MATRIX.md:14` 仍称输出默认脱敏，与最新范围（默认开放、`--mask` 为 opt-in；`REFACTOR_REVIEW.md:8` 及 README/CLI/USAGE）不一致。均为既有文档漂移，本轮未改。
- **测试能证明/不能证明：** `pytest tests/test_packaging_boundary.py` → **4 passed in 0.03s**（`ruff check src tests` 全通过；`tools/build_registry.py` 有 5 个既有 F601 重复字典键，`ruff check src tests tools` 不通过，不在 CI Lint 范围且本轮未改）。4 项测试只证明 TOML `find.where`/package-data 前缀、包目录内禁名后缀未出现、发布脚本源码不含所列字面量且无 `copytree`、CI 文本无几个构建字符串、`.gitignore` 四行文本存在；**不能证明**实际 wheel/sdist/zip/exe 成员、模块闭包、归档不含敏感内容、`verify` 能挡泄密、Git 忽略有效、工作流语义、安装/发布成功或 Python 3.10 实跑。当前 `test_packaging_boundary.py` 未跟踪，提交后 CI 才会收集；本轮未构建任何产物，无可审实际归档。
- **未验证项：** 所有真实构建/安装/打包/解包、PyInstaller 模块闭包与 exe/zip 内容、wheel/sdist 实际成员与安装、GitHub Actions 实际运行、CI 网络行为、真实凭据有效性/轮换、完整 Git 历史密钥审计、release_entry 运行时；未读取敏感文件内容进行发布判定。等待主审，不进入下一阶段。

## 33. 最终跨模块只读交叉复核（本轮；仅文档订正，无代码改动）

- **范围与依据：** 以当前工作树为唯一事实源，只读重算依赖（模块级/函数内/条件/importlib 字面量，并对可枚举的非字面量动态调用做敏感性检查），AST 对照公开签名/旧入口并核对文档矛盾。只读子智能体 `final-cross-review` 独立交叉复核。未修改任何源码、未运行测试/构建/安装/外部业务/网络。主审已独立报告 **367 项定向测试及 Ruff 通过**；本轮未复跑，不把旧计数当作本轮独立证据。
- **依赖现状：** 当前 **50 个模块**（35 个基线 + 15 个新增），**去重后有向包内导入边 178**、按位置/动态类别展开的标注条目 **195**、强连通组 **3**；与 `DEPENDENCY_INVENTORY.md` 逐行一致（已将口径修正为 178/195）。`redaction` 为叶子；`application`/`storage` 仅 stdlib 与内部纯依赖；`cli ↔ shell` 环已消除（`cli → shell` 仅延迟兼容边，`shell → cli_runtime`，`cli_runtime` 仅导入 `shell_ui`/`shell_context`，不再有 `sportrun.shell` 字面量）。字面量动态导入仅 `cli_runtime.py:367 proxy_bridge`、`:380 autoflow`、`:443 db`；非字面量动态调用为 `bootstrap.py:85,127`、`cli_runtime.py:404`、`doctor.py:44`（实际枚举目标补入后强连通组仍为 3）。
- **仍无法消除的源码循环（本轮未改，涉及外部/业务边界）：**
  1. `api.py:16`（顶层 `proxy_bridge`）→ `proxy_bridge.py:148`（`_service_probe` 函数内 `device_resolver`）→ `device_resolver.py:8`（顶层 `api`）→ `api`。
  2. `credentials.py:23`（顶层 `runner`）→ `runner.py:507`（函数内 `credentials`）→ `credentials`。
  3. `db.py:618`（函数内 `device`）→ `device.py:247`（函数内 `db`）→ `db`。
  这些是源码依赖环（后两组为函数内延迟导入），不代表 Python 启动必然失败；实际调用触发顺序未运行验证。
- **调用与旧入口核对：** 没有删除任何基线公开顶层函数/类；兼容新增仅如 `config.Config/ConfigError/validate_settings/load_settings`、`paths.RuntimePaths/resolve_paths`、`shell.main(..., execute=None)`/`execute_command`、`storage`/`application` 纯模块；`config/paths/cli/shell/privacy-redaction/storage-db/runner-autoflow-multirun` 旧入口与私有接缝仍在。既有静态不匹配仍记录：`bootstrap._run_py_module` 在 frozen 路径无法向无 `argv` 形参的 `wxapkg.main()` 传 argv（仅静态推断，未实测）；`credentials._load_json` 的 `FileNotFoundError` 分支已被 `read_json_file→ConfigError` 架空（返回默认值但多打印“读取失败”）。另有若干旧“导入泄漏”属性不再存在（如 `cli.argparse/cli_help/json/re`、`shell.os/shlex`、`privacy.re`、`autoflow.timedelta`），不属于声明的函数/类 API，若外部偶然依赖会不兼容。
- **本轮文档订正（仅通用模块文档）：** `ARCHITECTURE.md` 修正 CI“离线/不触网”、运行产物范围与错误注册表路径 `data/data/...`，并注明新增通用模块；`PRIVACY_AND_TRACES.md`/`OPSEC_MATRIX.md` 将“输出默认脱敏”改为身份默认完整、`--mask` 可选、日志自动脱敏，并补充代理探测的普通路径直连第三方 IP 回显；`部署指南.md` 同口径补充探测边界；`USAGE.md` 修正“读命令首次打开旧 schema 自动迁移”为只读报错并提示显式迁移；`REFACTOR_DESIGN.md` 改正 startup/reload 已恢复调用及 redaction 模块；`CLI.md` 增加 `--dry-run` 不等于只读/无副作用；`DEPENDENCY_INVENTORY.md` 修正 178/195 口径并记录非字面量动态调用；`INTERFACE_INVENTORY.md` 补 `storage/__init__.py` 的 `StoragePaths`；本文件顶部增加历史快照阅读口径、修正初始“四循环”为当前三循环、标注第 22 节为历史快照、修正第 30 节 49→50 的说明。无源码/配置改动。
- **仍不可证明/未验证：** 非字面量动态导入的任意运行时实参；各循环是否在某次调用触发及 Python 导入顺序；frozen 下 `wxapkg` 实际 argparse/退出码；Python 3.10 实跑；全量回归（本轮未复跑主审的 367 项与 Ruff）；真实网络/代理/TLS、微信身份/CDP、设备/getHome、账号同步、运动提交与风控；实际 wheel/sdist/exe/zip 内容、CI 实际运行、发布门禁（第 7 阶段静态边界仍 FAIL）、真实凭据有效性与完整 Git 历史审计。等待主审，不进入下一阶段。

## 34. 第 6 阶段百分号编码键名脱敏修复（本轮）

- **可复现缺口：** 修复前 `redaction.mask_text('https://example.invalid/?%74oken=fictional_value')` 与 `privacy.mask_text(...)` 均原样返回；根因是 `PERCENT_KV_RE` 的 key 只允许 `[A-Za-z_]` 开头，首字符以 `%HH` 编码的键无法进入百分号解码与敏感键判定分支。
- **修复（仅 `src/sportrun/redaction.py`）：** `PERCENT_KV_RE` 的键名 token 改为允许首字符和后续任意位置为 `%HH`，且键内排除 `%3D/%3d`（编码等号只由分隔符消费）：`(?:%(?!3[dD])[0-9A-Fa-f]{2}|[A-Za-z_])(?:[A-Za-z0-9_.\-]|%(?!3[dD])[0-9A-Fa-f]{2})*`。匹配后仍 `unquote` 并交既有 `_is_sensitive_key` 判定；prefix 含 `%` 的 guard、其他正则、KV_RE 调用顺序、`_mask_text` 其余逻辑与 `privacy.py` 兼容包装/接缝均未改。
- **测试（`tests/test_privacy_redaction.py`）：** 新增 4 个用例覆盖全编码键（`%74oken`、`%74%6F%6B%65%6E`）、混合编码（`to%6Ben`、`access%5Ftoken`）、编码分隔符 `%3D/%3d`（含值内原始 `=`：`%74oken%3Dfictional_value=ordinary` 必须整体脱敏为 `%74oken%3D****`）、非敏感编码键与周围文本不变、已脱敏 `%74oken=****` 与二次调用幂等；同时断言 `redaction.mask_text` 与 `privacy.mask_text` 一致。只读子智能体 `redaction-percent-review` 首轮确认核心修复但发现上述编码分隔符贪婪残余，收紧后复核确认残余关闭、无新键匹配回归或绕过。
- **本轮验证结果：** `pytest tests/test_privacy.py tests/test_privacy_redaction.py` → **31 passed in 0.11s**；`ruff check src tests` → **All checks passed**。仅改 `redaction.py`、对应测试与本报告，未改业务或系统逻辑。
- **非阻断残余（未扩大范围）：** 双重编码 `%2574oken=` / `%253D` 只解码一次仍不识别；`%3A` 编码冒号分隔、分隔符旁编码空白不支持；编码敏感键形状在 URL 路径/普通文本中也会被脱敏，与既有字面 `KV_RE` 口径一致。未重跑全量回归或外部/真实数据验证。等待主审，不进入下一阶段。

## 附录 A：关键文件/符号索引（审查证据）

| 文件 | 关键符号/位置 | 当前作用与处置 |
|---|---|---|
| `src/sportrun/cli.py` | `main`、`dispatch`、`_check_device_gate`、`_requires_business_gate`、`_install_argparse_friendly` | 入口/路由/门禁/启动副作用；第 2 模块拆分 |
| `src/sportrun/cli_help.py` | `COMMANDS`、`normalize_argv`、`print_help`、`print_command_help`、`FLOWS` | 帮助元数据与渲染；保留接口、消除漂移 |
| `src/sportrun/shell.py` | `main`、`_ctx`、`NEXT_HINTS` | 交互循环；去除与 cli 的循环与重复启动 |
| `src/sportrun/errors.py` | `EXIT_*`、`CommandError` | 统一错误；当前未接入 CLI |
| `src/sportrun/paths.py` / `config.py` | `project_root`、`ROOT`；`load_strict`、`save_atomic` | 路径/设置基础；第 1 模块 |
| `src/sportrun/db.py` | `_connect/_master/_migrate_schema`、`register_account`、`switch_account`、`enumerate_accounts`、`import_data`、`backup_database` | canonical SQLite；第 3 模块拆分并保留 façade |
| `src/sportrun/device_profiles.py` | `get_state`、`save_verified_profile`、`activate_profile` | 设备 extra 读写；改为事务/CAS，验证写路径第 5 模块禁用 |
| `src/sportrun/accounts.py` / `groups.py` | `main`、`cmd_set`、`cmd_delete`、`activate`；分组 CRUD | 账号/分组命令；迁到应用服务 façade |
| `src/sportrun/runner.py` | `post`、`get_wxlogin_code`、`start_run`、`punch_card`、`stop_run`、`upload_trajectory`、`build_meters_array`、`jitter_trajectory`、`build_runpoints`、`_do_run_inner` | 领域/外部/合成运动数据混杂；第 4/5 模块隔离 |
| `src/sportrun/morning.py` / `verify.py` / `autoflow.py` / `multirun.py` | `attempt_run`、`snapshot`、`run_auto`、`main`、`_restore` | 编排与写路径；第 4/5 模块 |
| `src/sportrun/api.py` / `proxy_bridge.py` | `SportRunAPI.request/invoke/smoke`、`probe_network`、`require_scope`、`activate_after_device`、`request` | 外部 HTTP/代理门禁；第 5 模块全部禁用，纯校验保留 |
| `src/sportrun/device.py` / `device_resolver.py` / `device_cli.py` / `device_catalog.py` | `resolve_profile`、`verify_candidates`、`resolve_account_device`、目录展示 | 归入第 3（schema/extra）、第 4/5（禁用）模块；目录只读数据可留 |
| `src/sportrun/credentials.py` / `keys.py` / `bootstrap.py` / `nodeutil.py` / `wxapkg.py` / `srlib.py` | `detect_current_credential`、`sync_credential`、`extract`、`download`、`run`、`save` | 凭据/安装/文件写边界；移入 quarantine，不打包 |
| `src/sportrun/repair.py` / `doctor.py` | `repair_tasks`、`repair_device`、`_run` | 体检只读规则可留；修复/外部系统写禁用 |
| `src/sportrun/privacy.py` / `opsec.py` | `mask_text`、`redact_obj`、`scrub_logs`、`harden_config`、`audit_event`、`verify_audit`、`purge`、`trace_report` | 第 6 模块拆分脱敏/审计，删除假成功与系统调用 |
| `pyproject.toml` / `.github/workflows/ci.yml` / `tools/build_release.py` | 项目配置、CI jobs、`assemble`、`verify`、`build_exe` | 第 7 模块；资源打包、Python 3.10、产物门禁 |
| `tests/conftest.py` 及 `tests/test_*.py` | 临时根夹具、`test_cli_help_is_pure_without_db`、`test_single_db`、`test_proxy_bridge` 等 | 第 2–7 模块逐步替换网络/主机依赖为 fake 并补安全不变量；静态审查时未运行，第 1 模块仅运行第 8.3 节列明的定向范围 |
| `docs/ARCHITECTURE.md` / `ACCOUNT_ARCHITECTURE.md` / `数据库.md` / `CLI.md` / `PRIVACY_AND_TRACES.md` / `部署指南.md` / `SECURITY.md` | 架构、CLI、存储、隐私、安全声明 | 第 1–7 模块随代码同步修文档；不以旧文档为验收依据 |
