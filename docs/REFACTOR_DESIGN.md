# 模块设计与验收矩阵

本文件区分当前实现和建议设计。语言为 Python 3.10+，命令行使用 argparse，数据库使用标准库 sqlite3，测试使用 pytest 和 Ruff。Python 3.10 的实际运行尚未验证。

## 模块关系

```mermaid
flowchart TD
    Entry["cli.main"] --> Runtime["cli_runtime.resolve_request"]
    Runtime --> Plan["CommandPlan"]
    Plan --> Execute["cli_runtime.execute_plan"]
    Execute --> UI["shell_ui.run_session"]
    UI -. "execute 回调" .-> Runtime
    Execute --> Config["配置与路径"]
    Execute --> Handlers["既有命令处理器"]
    Handlers --> DB["db.py 领域存储入口"]
    DB --> Storage["storage 通用原语"]
    Handlers --> App["application 离线规则"]
    Handlers --> External["外部集成边界"]
    Handlers --> Privacy["privacy 脱敏"]
```

图中是职责和参数流向的概览，部分边由兼容入口间接实现。逐文件静态导入见 [源码依赖清单](DEPENDENCY_INVENTORY.md)。外部集成仅记录职责与风险，本轮不迁移或优化虚构记录、身份模拟和规避检测的能力。

## 1. 配置与路径

当前由 `paths.resolve_paths(env, *, frozen, executable, package_file)` 计算 `RuntimePaths`，`config.load_settings(path, *, runtime_paths)` 返回配置对象。保留 `project_root`、`load`、`load_strict`、`save` 和 `save_atomic`。显式路径优先级和默认路径应由路径层统一管理。配置层负责格式校验和原子写入，调用方负责展示错误。

建议继续用虚构配置验证环境覆盖、缺失文件、非法 JSON、字段类型和写入失败。严格校验与旧行为有差异，迁移前应登记调用方依赖的异常类型。证据为 `tests/test_config_paths_refactor.py`。

## 2. 命令行与交互

```mermaid
sequenceDiagram
    participant C as cli.main
    participant R as cli_runtime
    participant U as shell_ui
    participant E as errors
    C->>R: argv
    R->>R: resolve_request 生成 CommandPlan
    R->>R: execute_plan 接收计划
    R->>U: 交互入口传入 execute 回调
    U-->>R: 用户输入交给回调
    U->>E: system_exit_code 规范退出码
```

`resolve_request(argv)` 返回不可变的 `CommandPlan`，`dispatch(argv, startup=True)` 保留调用入口。`shell.main(argv=None, startup=True, execute=None)` 通过回调复用交互循环。解析阶段应保持无外部副作用，展示上下文由 `shell_context` 提供。异常显示和退出码统一由 `errors` 处理。

验收覆盖帮助、版本、非法参数、退出、回调参数传递和循环依赖。现有测试见 `tests/test_cli_runtime_refactor.py`、`tests/test_cli_dependency.py`、`tests/test_shell.py`、`tests/test_exit_code_contract.py`。启动检查与长驻配置刷新已恢复调用（见 `cli_runtime.execute_plan`）；`startup_apply` 分类及 `multi plan/--dry-run` 门禁与基线仍有差异，尚未完全签收。

## 3. 存储

```mermaid
sequenceDiagram
    participant D as db.py
    participant S as storage.schema
    participant C as storage.connection
    participant T as storage.transaction
    D->>S: 显式路径、目标版本、就绪回调
    S-->>D: 状态和版本
    D->>C: 路径、状态、初始化回调
    C->>T: 新库初始化事务
    T-->>C: 提交或回滚
    C-->>D: SQLite 连接
```

通用层不读取环境变量，不决定业务表迁移。`schema_status` 返回状态与版本，`connect_database` 接受初始化回调，`transaction` 管理提交和回滚。`backup_snapshot(source, target)` 返回快照路径。`db.backup_database(out=None)` 保留 JSON 导出及原返回结构，领域 SQL 和默认路径保留在 `db.py`。

验收使用临时 SQLite 库，覆盖只读访问、版本异常、提交失败、备份失败和 JSON 导入兼容。证据为 `tests/test_storage_primitives.py` 和 `tests/test_storage_refactor.py`。Windows 文件占用、多进程竞争和崩溃恢复仍需单独验证。

## 4. 离线应用层

`application.planning` 接收显式时间与数值，`application.batch` 接收调用方提供的行和选择条件，`application.status.build_status_report` 接收统计及配置摘要。结果使用 `application.results` 的冻结数据类。保留已有调用形式，避免纯规则直接读取数据库或导入外部适配器。

验收覆盖边界值、非法输入、选择歧义和时间边界，见 `tests/test_application_planning.py`。部分新接口目前仅在测试中使用。涉及真实外部操作的编排未迁移。

## 5. 外部集成

本轮仅静态审查公开签名、调用方和依赖。既有外部集成的真实运行、身份及网络行为未验证。保留风险记录，不对伪造记录、身份模拟或规避风控的能力提供优化、迁移或执行指导。

## 6. 隐私

纯脱敏由独立 `redaction` 模块提供（`mask_text`/`redact_obj`/`redact_json`），`privacy` 保留兼容包装与 `privacy.mask_text`/`privacy.redact_obj` 等必要接缝。异常回退不得输出原敏感值。测试见 `tests/test_privacy.py` 和 `tests/test_privacy_redaction.py`。编码变体覆盖有限，日志清理和审计链尚未独立拆分。

## 7. 打包与 CI

现有静态测试检查配置文本和指定目录，见 `tests/test_packaging_boundary.py`。它无法证明实际归档内容。CI 安装依赖可能联网，现有发布流程仍收集高风险工具。本轮未修改发布配置，未构建或发布，打包验收未通过。

## DSH 执行与审查顺序

1. 按 1 至 7 顺序处理，每次限定文件范围、接口契约和离线测试。先记录基线，再实现允许的通用变更。
2. 为当前模块安排只读子智能体核对调用点、参数、异常、依赖和失败路径。主审独立复跑对应测试与 Ruff。
3. 发现阻断回归时留在当前模块修复。审查范围内无法验证的行为明确登记，禁止将静态检查视为运行验证。
4. 每个模块提交证据和遗留项后停止，等待主审放行下一模块。最终复核全包依赖、接口参数及基线差异，发现通用问题时回到对应模块。
5. 不执行真实服务、身份模拟、虚构记录或风控相关操作，不构建或发布包含这些能力的产物。
