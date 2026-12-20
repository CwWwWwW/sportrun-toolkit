# 当前源码模块依赖清单

静态 AST 分析包内导入。包含函数内、条件导入和 importlib.import_module 的字符串字面量。动态拼接导入、运行时调用与属性重导出可能未被识别。模块级导入也可能处于条件分支。

模块数 50；去重后的有向包内导入边 178；按位置/动态类别展开的标注条目 195；互相可达的模块组 3。

## 循环依赖组

- `sportrun.api`、`sportrun.device_resolver`、`sportrun.proxy_bridge`
- `sportrun.credentials`、`sportrun.runner`
- `sportrun.db`、`sportrun.device`

## 逐模块依赖

括号标注函数内导入或动态字面量导入。其余为模块级语法位置。一个目标可能同时出现在多种位置。

- `sportrun` → 无识别到的包内导入
- `sportrun.accounts` → `sportrun`（函数内）、`sportrun.config`、`sportrun.credentials`（函数内）、`sportrun.db`（函数内）、`sportrun.device_cli`（函数内）、`sportrun.device_profiles`（函数内）、`sportrun.opsec`（函数内）、`sportrun.paths`、`sportrun.privacy`（函数内）
- `sportrun.api` → `sportrun`（函数内）、`sportrun`、`sportrun.config`、`sportrun.db`（函数内）、`sportrun.device`、`sportrun.paths`、`sportrun.privacy`、`sportrun.proxy_bridge`、`sportrun.server_errors`
- `sportrun.application` → 无识别到的包内导入
- `sportrun.application.batch` → `sportrun.application.results`
- `sportrun.application.planning` → 无识别到的包内导入
- `sportrun.application.results` → 无识别到的包内导入
- `sportrun.application.status` → `sportrun.application`、`sportrun.application.planning`、`sportrun.application.results`
- `sportrun.autoflow` → `sportrun`（函数内）、`sportrun`、`sportrun.application`、`sportrun.application.planning`、`sportrun.config`、`sportrun.morning`（函数内）、`sportrun.opsec`、`sportrun.privacy`、`sportrun.runner`
- `sportrun.bootstrap` → `sportrun`（函数内）、`sportrun.opsec`（函数内）、`sportrun.paths`、`sportrun.privacy`（函数内）
- `sportrun.cli` → `sportrun`（函数内）、`sportrun`、`sportrun.cli_runtime`、`sportrun.shell`（函数内）
- `sportrun.cli_help` → `sportrun`、`sportrun.paths`
- `sportrun.cli_parser` → 无识别到的包内导入
- `sportrun.cli_runtime` → `sportrun`（函数内）、`sportrun`、`sportrun.autoflow`（动态字面量）、`sportrun.cli_help`、`sportrun.cli_parser`、`sportrun.config`（函数内）、`sportrun.db`（函数内）、`sportrun.db`（动态字面量）、`sportrun.device`（函数内）、`sportrun.errors`、`sportrun.proxy_bridge`（动态字面量）、`sportrun.shell_context`（函数内）、`sportrun.shell_ui`（函数内）
- `sportrun.config` → `sportrun.paths`
- `sportrun.credentials` → `sportrun`（函数内）、`sportrun`、`sportrun.config`（函数内）、`sportrun.db`（函数内）、`sportrun.device_cli`（函数内）、`sportrun.device_profiles`（函数内）、`sportrun.opsec`（函数内）、`sportrun.paths`、`sportrun.privacy`、`sportrun.runner`
- `sportrun.db` → `sportrun`（函数内）、`sportrun`、`sportrun.config`（函数内）、`sportrun.device`（函数内）、`sportrun.paths`、`sportrun.privacy`（函数内）、`sportrun.storage`
- `sportrun.device` → `sportrun`（函数内）、`sportrun`、`sportrun.config`、`sportrun.db`（函数内）
- `sportrun.device_catalog` → 无识别到的包内导入
- `sportrun.device_cli` → `sportrun`、`sportrun.config`、`sportrun.db`、`sportrun.device`、`sportrun.device_catalog`、`sportrun.device_profiles`、`sportrun.device_resolver`、`sportrun.proxy_bridge`
- `sportrun.device_profiles` → `sportrun`（函数内）、`sportrun.db`（函数内）
- `sportrun.device_resolver` → `sportrun`、`sportrun.api`、`sportrun.device_profiles`、`sportrun.proxy_bridge`
- `sportrun.doctor` → `sportrun`（函数内）、`sportrun.config`（函数内）、`sportrun.opsec`（函数内）、`sportrun.paths`、`sportrun.privacy`（函数内）
- `sportrun.errors` → 无识别到的包内导入
- `sportrun.groups` → `sportrun`、`sportrun.db`
- `sportrun.keys` → `sportrun`（函数内）、`sportrun`、`sportrun.opsec`（函数内）、`sportrun.paths`、`sportrun.privacy`、`sportrun.srlib`
- `sportrun.morning` → `sportrun`（函数内）、`sportrun`、`sportrun.opsec`（函数内）、`sportrun.runner`、`sportrun.server_errors`
- `sportrun.multirun` → `sportrun`（函数内）、`sportrun`、`sportrun.application`、`sportrun.application.batch`、`sportrun.config`、`sportrun.db`、`sportrun.errors`、`sportrun.morning`（函数内）、`sportrun.paths`、`sportrun.privacy`（函数内）、`sportrun.runner`
- `sportrun.netcheck` → `sportrun`（函数内）、`sportrun`、`sportrun.api`（函数内）、`sportrun.proxy_bridge`
- `sportrun.nodeutil` → `sportrun.paths`
- `sportrun.opsec` → `sportrun`（函数内）、`sportrun.api`（函数内）、`sportrun.device`（函数内）、`sportrun.paths`、`sportrun.privacy`（函数内）、`sportrun.proxy_bridge`（函数内）
- `sportrun.paths` → 无识别到的包内导入
- `sportrun.privacy` → `sportrun`、`sportrun.paths`、`sportrun.redaction`
- `sportrun.proxy_bridge` → `sportrun`（函数内）、`sportrun.config`（函数内）、`sportrun.db`（函数内）、`sportrun.device`（函数内）、`sportrun.device_resolver`（函数内）、`sportrun.paths`
- `sportrun.proxy_cli` → `sportrun`、`sportrun.proxy_bridge`
- `sportrun.redaction` → 无识别到的包内导入
- `sportrun.repair` → `sportrun`（函数内）、`sportrun`、`sportrun.config`（函数内）、`sportrun.credentials`（函数内）、`sportrun.db`、`sportrun.device`（函数内）、`sportrun.doctor`、`sportrun.keys`（函数内）、`sportrun.nodeutil`、`sportrun.opsec`（函数内）、`sportrun.paths`、`sportrun.privacy`（函数内）、`sportrun.privacy`、`sportrun.runner`（函数内）、`sportrun.runner`、`sportrun.server_errors`
- `sportrun.runner` → `sportrun`（函数内）、`sportrun`、`sportrun.application`、`sportrun.application.planning`、`sportrun.config`、`sportrun.credentials`（函数内）、`sportrun.db`（函数内）、`sportrun.device`、`sportrun.nodeutil`、`sportrun.opsec`、`sportrun.paths`、`sportrun.privacy`、`sportrun.proxy_bridge`、`sportrun.server_errors`
- `sportrun.server_errors` → 无识别到的包内导入
- `sportrun.shell` → `sportrun`、`sportrun.cli_help`、`sportrun.cli_runtime`、`sportrun.shell_context`、`sportrun.shell_ui`
- `sportrun.shell_context` → `sportrun`（函数内）、`sportrun`、`sportrun.db`（函数内）、`sportrun.device`（函数内）、`sportrun.device_cli`（函数内）、`sportrun.errors`、`sportrun.proxy_bridge`（函数内）
- `sportrun.shell_ui` → `sportrun`、`sportrun.cli_help`、`sportrun.errors`
- `sportrun.srlib` → 无识别到的包内导入
- `sportrun.storage` → `sportrun.storage.backup`、`sportrun.storage.connection`、`sportrun.storage.schema`、`sportrun.storage.transaction`
- `sportrun.storage.backup` → `sportrun.storage.connection`
- `sportrun.storage.connection` → `sportrun.storage.transaction`
- `sportrun.storage.schema` → `sportrun.storage.connection`
- `sportrun.storage.transaction` → 无识别到的包内导入
- `sportrun.verify` → `sportrun`、`sportrun.runner`
- `sportrun.wxapkg` → 无识别到的包内导入

## 复核方式

模块依赖不等同运行时调用。循环组需结合导入时机、条件分支和调用方进一步核对。该清单未执行项目代码。

未静态解析的非字面量动态调用有 `bootstrap.py:85,127`、`cli_runtime.py:404`、`doctor.py:44`；按可枚举的实际调用点补入候选边后，强连通组仍为上述 3 组（仅是静态敏感性检查，不证明运行时行为）。
