## SportRun Toolkit v0.6.0

### 单库架构（schema v3）
- 唯一活动数据库 data/db/master.sqlite3；移除物理分库、subdbs 注册表、分库路由/创建/转移/导入/对账代码。
- accounts.openid 仍是唯一主键；userid 普通字段；status（active/archived）作为生命周期，删除写 tombstone。
- 逻辑分组 account_groups/group_members 存在 canonical DB；一个账号可属多组；删除分组不删除账号。
- 新增 db.enumerate_accounts(group=None, include_archived=False) 作为唯一账号选择服务：稳定 openid 排序、未知分组报错、排除 archived/非法 openid、不受本地完成状态过滤。
- multi 批次开始冻结枚举结果；account list、multi、group 相关入口共享同一选择规则。
- 新增 account archive/restore；account list 默认 canonical（--saved 查看旧 accounts.json 镜像）。
- account discover 先校验/注册 canonical，再同步 config；注册与分组写入同一事务。
- 移除 CLI：db subdbs/create/rename/transfer/import 与 --db/--delete-empty-subdb；db 保留 init/info/check/verify/reconcile/backup/export/import-json/query/active/list/show/set/delete。
- v2->v3 迁移：迁移前 SQLite 快照，保留 master canonical 账号/分组/历史，DROP 旧 subdbs/accounts.subdb/enabled；旧物理分库文件不读取、不自动删除、不自动合并（用户接受重新录入）。
- 旧 bundle 导入只取 master canonical 部分并 warning；拒绝未来 schema；server_feedback 与本地历史分离。

### 设备配置 / 000017
- WMPF/`creds sync`、`account discover` 和 `account set/import` 的新账号统一写入 `device_setup_required=true`；交互终端固定进入 `device resolve`，非交互终端返回下一步提示，解析前业务命令被阻止。
- 新增版本化 `device_catalog/` 与 `device` 命令：平台 → 品牌 → 系列 → 营销机型 → 地区/版本 → 精确字段的有限选项树，不接收自由品牌/型号/UA、HAR/API 导入或未知设备恢复。
- 同一父节点下多个编号/地区版本必须在标签中显示精确 `MODEL=` 与 `BRAND候选`；审计穷举全部叶节点标签并验证唯一，修复 Galaxy S4/S5、Alcatel 3L、Micromax Bolt 等无法区分的问题。
- iOS 按 28 项逆向 `unknown<硬件标识>` 映射生成最多 4 个有序候选；Android 保留来源精确 `Build.MODEL`，零售品牌/厂商归属只生成 1–4 个有界 `Build.BRAND` 验证候选，由 `getHome` 确认；HarmonyOS 共享 JS 改写只作诊断，未验证原生 bridge 字段只进入不可选 deferred 列表。
- `getHome` 状态机：000000 保存 canonical 账号档案；000017 才继续下一候选；000016/其他业务码/非 JSON/5xx 立即停止；网络异常最多重试一次。只读验证不调用写接口，并限制最多 4 个候选、间隔约 1.2 秒。
- canonical `accounts.extra.device_profiles` 保存 verified/rejected、激活档案、选项路径和验证时间；已验证账号档案优先于 legacy 覆盖与全局配置。状态损坏或 DB 读取失败时 fail closed。
- 已有档案时交互终端可选择复用或只读验证另一设备；本地已有两个不同档案时在首个请求前警告，成功、拒绝、业务错误和传输错误都会保留槽位可能已满的提示。
- 目录同时收录 MobileModels 与 Google Play Supported Devices 的版本化快照；用生成器规则和独立审计 golden 规则过滤已识别的平板、电视、手表、音频、车载、相机、POS 等非手机行，Google-only 行不虚构销售地区。目录按来源候选、品牌候选、地区未知、OS 兼容性未知和 deferred 分层，不把快照数宣称为市场全量或运行时已验证覆盖；没有精确原生 Build.BRAND 的华为智选型号只保留 deferred。
- 移除 `account set --device-*`、`opsec --fix-profile`、发布包 HAR 设备提取工具；旧 `repair device` 仅允许对已存在且匹配的 brand/model 修复本地 UA 一致性，不能选择或猜测设备。
- 独立审查新增 golden 审计：生成规则与审计规则分离，覆盖 MiTV/ACTAB/KidsTab/NovaTab/Clempad/POS 等非手机样本、已知手机防误删样本、全部叶选项标签唯一性、品牌候选 1–4、运行时品牌未过度声明、来源文件全分类和哈希复现。
- 新增版本化 `data/device_catalog/form_factor_overrides.json`，显式排除名称规则难识别的平板专营厂商、交互白板、企业话机和机顶盒共 353 条，并随发布包提供；超过 4 个品牌候选的条目会完整进入 deferred，禁止静默截断。
- MobileModels 数据归属和 CC BY-NC-SA 4.0 条款见 `DEVICE_CATALOG_SOURCES.md` 与随包许可证；来源提交、哈希、过滤统计和覆盖率写入 `catalog_metadata.json`。

### 项目自有 Tor 严格转发
- 新增 `tor_bridge.py` / `tor_cli.py` 与 `sportrun tor provision|start|stop|verify|status|test`，完全移除 Clash/7897 项目集成。
- 固定 Tor Expert Bundle 15.0.26（SHA-256 `c1988c701de2f24f7d098d1d6d7f507b58f27740d097f29c246e0524d639b252`）；只安全解包 `tor/`、`data/`、`docs/` 到 gitignored `work/tor`，迁移时保留该目录并运行 `tor start`。
- 项目 SOCKS5 固定 `127.0.0.1:19050`，Control 固定 `127.0.0.1:19051` 且仅使用本地 cookie；torrc 固定 `ExcludeExitNodes {cn},{hk},{mo},{tw}`，GeoIP 验证 30 分钟过期。
- API、runner、设备解析、bootstrap、netcheck、OPSEC 统一走 `tor_bridge`；`require_tor=true` 时 Tor 停止、bootstrap/circuit 未就绪、哈希变化、验证过期或出口无法确认均 fail closed，不回退旧代理或直连。
- transport 按 direct → WebTunnel → Snowflake → obfs4 尝试。本机实测 WebTunnel 完成 bootstrap 100% 并验证到非禁行国家；公网 HTTPS 正常。10 个有效 Tor exit 国家（US/DE/NL/FR/SG/JP/KR/AU/CH/SE）访问 `go.sportoa.com` 目标 IP 均超时；同一 circuit 能访问 Cloudflare/Microsoft/Example，却无法访问百度/QQ/阿里云/SportRun，而普通海外代理可访问 SportRun。根因是中国大陆入口侧对 Tor exit 连接的整体丢弃，不是 SportRun 应用层单站拒绝或本地 DNS；客户端无法再区分 GFW、ISP 与云入口。

### 验证
- pytest 263 passed；ruff 全绿；设备目录 45 项独立审计通过（entries=44,649，Android=44,473，iOS=174，OHOS 可选=0，deferred=1,362，缺少原生品牌 deferred=46，品牌候选超过 4 而 deferred=2）；CLI 单库/枚举/分组/migration/设备配置/Tor 严格转发 smoke。

### 构建
- 版本：v0.6.0；
- 发布实测：`sportrun-win-x64-v0.6.0.zip`，SHA256 `2dfc9f12a8efbc608c033fa3053307a0714a2009988c43294492497d22687000`；解包 exe 包含 `tor` 严格转发命令与文档，此前 device catalog/许可证/形态校正表校验继续通过。
## SportRun Toolkit v0.5.0

### 账号存储 / 分组架构（schema v2）
- 主库 master.sqlite3 作为 canonical store：`accounts.openid` 主键、`account_groups`、`group_members`、`tombstones`、`server_feedback`。
- 物理分库 `sub-*.sqlite3` 降为账号数据分区，不再承担身份/分组判定。
- 新增 `group` 命令：list/show/create/delete/add/remove/move/import；一个账号可属于多个逻辑分组，导入保留源分组，移动只移除源分组。
- 新增统一注册服务 `db.register_account`：openid 校验、幂等、userid 冲突显式报告、默认分组、tombstone 不复活。
- 账号切换统一收口到 `db.switch_account`（config + accounts.json + DB active）。
- 新增 `account discover`：复用现有微信 authLogin 发现流程，注册 canonical 账号并可加入指定分组。
- 新增 `db reconcile`：幂等对账主库/分组/悬空成员；启动扫描收养未登记分库时**登记原文件而非新建空库**。

### 任务状态隔离
- 本地 runs/account_daily/state 仅作诊断，不再作为执行判定依据；删除 `ignore_local_done` 死参数。
- 新增 `server_feedback`：保存真实服务端 retcode（字符串保留前导零）、retmsg、detail_id、attempt_ts；不把超时/无响应/异常伪造为成功。
- `runner/morning` 执行结束记录真实 start/stop 反馈；账号跳过只来自运行失败、用户手动跳过或服务端反馈。
- startup 不再自动导入 legacy；`db init` / `db check --import-legacy` 为显式迁移入口。

### 数据安全与迁移
- v1→v2 迁移前 SQLite backup API 快照；schema_version 版本闸门；旧库缺列自动补齐。
- export/import 包含 groups/members/server_feedback/tombstones；拒收未来版本；导入 tombstone 账号跳过。
- 导入分库文件按原路径登记，不再产生“空壳分库”；主库字段不拿旧分库覆盖非空 canonical 值。
- 删除账号保留主库历史 runs/daily/artifacts/server_feedback，写 tombstone，分组关系清理。
- 备份目录跟随 `SPORTRUN_DB_DIR`；`data/db-backups/` gitignore。

### CLI / 测试
- 新增 group / account discover / account list --canonical / account show --openid / db reconcile。
- 修复 `--` 后参数丢失、选项值 help 被误判为帮助（db/account/group 原生命令交 argparse）。
- 只读命令（db list/info/show/verify/query、group list/show、account list/show、multi plan）不触发 legacy 导入；主库不存在时不自动建库。
- pytest 215 passed；ruff 全绿。

### 构建
- 版本：v0.5.0；
- 产物 SHA256：8602be72734c1bf2848f26bde3fb19678c5bc6f50691341e07d3efb9b6ff2772
## SportRun Toolkit v0.4.9

### 多账号遍历修正
- 非交互终端不再一律中止：若当前微信身份已经是目标账号，直接执行；只有身份不一致且无法人工切换时才中止（rc1）。
- 这一修正使单账号/已就绪账号可安全用于计划任务或脚本，同时保留多账号人工切号闸门。

### 真实链路验证
- 使用 v0.4.8 后的源码真实执行 `multi run --task health --accounts wechat-t4fWwk --yes`：
  - startRun 000000，4 个打卡点全部 000000，475s/1.52km，stopRun 000000，轨迹上传 000000；
  - DB 新增 2026-12-10 记录，multi 输出 `status: ok`、`aborted: false`、rc=0；
  - 运行前后的身份/账号恢复与 DB active 正常。
- 之前被中断的遗留跑步记录由内核自动识别并用 stopRun 结束，验证了 000012 恢复路径。

### 验证
- pytest 178 passed；ruff 全绿；真实库 verify ok（3 runs / 3 daily）。

### 构建
- 版本：v0.4.9；
## SportRun Toolkit v0.4.8

### 审计后修复（全量 bug 扫尾）
- **db delete --all 备份补全**：按“所有将被删除文件”逐一备份，包含未登记/孤儿分库文件；删除改用“先移入 trash、全部成功才提交”，文件占用时回滚，不再删一半/假成功。
- **多账号恢复**：批次前完整快照 config、accounts.json、DB active；即使原 config 无 openid，结束后也恢复原状，不再残留最后一个账号身份。
- **账号状态一致**：db active 原子同步 config（含 schoolId）、accounts.json.active、DB active；db set 支持别名；import-json 幂等复用同名分库，重复导入不再产生 dup-a-2/3。
- **账号写入保护**：account set/import 拒绝打码/占位 openid/userid；删除当前账号时清除 config，避免后续命令继续用已删身份。
- **危险操作确认**：opsec purge 新增 --yes/--dry-run 与确认闸门；NUL/管道 stdin 下优雅 rc2；uninstall/purge 脚本显式 --yes。
- **输入/编码鲁棒性**：config 兼容 UTF-8 BOM 与 GBK/ANSI；init 输入 EOF 不再 traceback，校验 campus/配速/里程；multi 拒绝 6:75、非交互无账号 rc2；db import EOF 不再异常；run --check 对 NET_ERR 返回失败。
- **错误流**：db delete 非交互、query 写拒绝、db 顶层异常改为 stderr；db verify 损坏库返回 JSON。
- 清理任务计划脚本参数，修复 opsec 重复 --all。

### 验证
- pytest **178 passed**；ruff/compileall 全绿；
- 隔离真实矩阵 112/112（CLI/DB 删除备份/编码/本地链/exe 发布包）；
- 真实微信登录/刷卡/联网链路仍需本机人工验收，本轮未伪造。

### 构建
- 版本：v0.4.8；
## SportRun Toolkit v0.4.7

### 多账号遍历（按“只加循环”重构）
- 遍历只是循环：选账号 -> 等待用户手动切 PC 微信 -> 校验身份 -> 调用现有 runner/morning 内核；
- 不再使用本地“今日已完成”记录自行跳过；数据库禁用标记也不再自动跳过；
- 跳过只来自运行失败、用户输入 s 手动跳过，或服务端返回的失败/000005 反馈；
- 非交互终端无法等待切号时明确失败并中止，不伪装成跳过；
- 恢复批次锁，避免多个批次同时运行；结束后恢复原账号配置与 active 记录。

### 数据库删除 / 安全网
- 新增 `db delete --all [--yes]` 删除整个数据库（主库+全部分库）；
- 删除前自动 JSON 备份到 data/db-backups/；文件被占用或未删干净会报错，不再静默成功；
- 删除后禁止 legacy 自动复活；显式 `db init` 可重新导入；
- 新增 `db backup`（一致性 JSON 备份）、`db verify`（PRAGMA integrity_check），补齐 help 与文档；
- 拒绝把打码 openid/userid 写入数据库；legacy 迁移遇到打码 artifact 记为 orphan 而不是崩溃。

### 架构 / 编码
- 新增 errors.py 统一退出码；命令注册表与模块映射增加一致性测试；
- Windows 非 TTY 输出按父控制台代码页选择编码，stdin/stdout/stderr 统一处理；launcher 设置 UTF-8；
- 程序不引用任何外部 Agent/DSH 路径或权限。

### 架构对比
- 调研并借鉴热门 CLI/工具做法：ruff/uv（命令+help 子命令）、gh（退出码/账号切换）、SQLite backup/integrity_check、PEP 540/528（Windows 编码）；
- 分层与借鉴记录在 docs/ARCHITECTURE.md，命令模板记录在 docs/CLI.md。

### 验证
- pytest 167 passed；ruff/compileall 全绿；
- 源码 CLI 实测：db verify/backup、db delete --all（隔离根）、迁移打码 artifact、multi plan、非交互切号失败路径；
- 发布包 exe 已构建验证。

### 构建校验
- 版本：v0.4.7；
- 产物 SHA256：193db688deab3ad1e7011a2ab5563e822a4291cd28076f29c754e5a651262ff2
## SportRun Toolkit v0.4.6

### 行为调整（CLI 模板化）
- 顶层/命令帮助重做为热门 CLI 模板：用法 / 命令（分组）/ 选项 / 示例 / 退出码 / 更多；`help <命令>` 与 `<命令> --help` 统一由同一注册表渲染；
- 规范子命令写法并保留旧参数兼容：`run check|start|auto`、`morning watch|test|now`、`verify compare|baseline|watch`、`privacy check|harden|scrub|clipboard`、`opsec check|verify|purge|trace|fix-profile|egress`、`api smoke|registry|invoke|call`、`bootstrap check|run`、`creds detect|sync`、`multi run|plan`、`keys extract`、`doctor check`；旧写法（`run --check` 等）继续可用，并在帮助“兼容写法”中列出；
- 通用短选项：`-y`=`--yes`、`-q`=`--quiet`（仅对支持的命令生效；不提供语义易冲突的 `-n`）；
- 帮助/版本为纯输出路径：不建库、不做启动检查、不 import 业务模块；`help 未知命令` 返回 rc=2；未知命令/加载失败/执行异常统一走 stderr；
- 退出码文档化：0 成功 / 1 运行失败 / 2 用法错误 / 3 命令加载失败 / 130 已中断；
- `--dry-run` 时启动检查不再 apply 数据库写操作；
- 修复 SystemExit 字符串 code、模块 import 期 SystemExit 崩溃问题。

### 版本对齐
- `pyproject.toml` 与 `__init__.__version__` 对齐 0.4.6；新增 `tools/check_version.py` + CI 版本守卫；发布包 README.txt 自动写入版本号；docs 版本引用同步。

### 文档
- 新增 `docs/CLI.md`：命令模板、每类命令参考的热门 CLI 来源（ruff/uv/cargo/git/gh/clig.dev/Heroku 等）、旧写法对照、退出码与版本对齐；
- README 与 USAGE 改为规范子命令写法，保留旧参数兼容说明；docs/README 增加 CLI 参考入口。

### 构建校验
- 版本：v0.4.6；pytest 154 passed；ruff/compileall 全绿；
- 产物 SHA256：b337c3f2e64fbe6f76214e50efa78bd2ee613050cd117dd28a25bd4f56af9df3（dist/sportrun-win-x64-v0.4.6.zip）。

## SportRun Toolkit v0.4.5

### 修复
- 参数错误统一为中文友好提示：缺少必需参数、未知参数、取值无效、缺少值等不再直接输出 argparse 英文 usage/error；
- 所有 CLI 子命令显式设置友好 prog（如 `sportrun db delete`），不再出现 `python.exe ...` 启动器前缀；
- `keys` 支持 `--help`，未知参数返回 rc=2（此前会直接执行提取）；
- `bootstrap` 在 `tools/WMPFDEBUGGER_PIN.json` 缺失时不再抛 NameError，改为清晰中文提示；
- `-help` 输出中的 usage 同样使用 `sportrun ...` 友好名称。

### 构建校验
- 版本：v0.4.5；pytest 144 passed；ruff 全绿；
- 产物 SHA256：35dc80c0bdf21506c5f458f08e668fb59dc61b613398cf3357d6b22eb3a1f1fc

## SportRun Toolkit v0.4.4

### 行为调整
- 完整 `--mask` 覆盖：db list、db show、account list/show、creds、status、run --check；默认显示完整账号，加 --mask 打码；
- `db list` 增加 userid 列，默认完整 openid/userid；--mask 同时打码两列；--show-secret 兼容；
- 日志、审计、异常信息仍保持脱敏。

### 文档
- README、绿色版 README、USAGE、数据库、部署指南同步参数说明；shell 菜单/help 增加 --mask 提示。

### 构建校验
- 版本：v0.4.4；pytest 139 passed；ruff 全绿；
- 产物 SHA256：04c902960bb49d034cb0dba2cfd76ef42aaf0fac6ef4eb19f17fe437b763c5cf

## SportRun Toolkit v0.4.3

### 文档/帮助修正
- 明确账号信息默认完整显示；`db list --mask`、`account list/show --mask` 打码；
- 明确 `db list --show-secret` 为兼容旧参数，与 `--mask` 同时给出时以 `--mask` 为准；
- README、使用手册、数据库、部署指南、`-help`/`help db`/`help account` 同步参数说明；
- 修正 release notes 中 `db list` 显示范围（只显示 openid，不显示 userid）。

### 构建校验
- 版本：v0.4.3；pytest 138 passed；ruff 全绿；
- 产物 SHA256：72b1aba3ee258bb3b239dc8aaac191829f21e0fc4b728062bb56d3a063441f3a

## SportRun Toolkit v0.4.2

### 行为调整
- 账号信息默认完整显示：`db list` 显示完整 openid，`account show/list`、`account set/use` 回显、`creds`、`autoflow status/banner`、`run --check` 显示完整 openid/userid；
- `db list --mask` / `account show|list --mask` 可打码；`db list --show-secret` 保留为兼容旧参数（默认已完整，与 `--mask` 同时给出时以 `--mask` 为准）；
- 日志、审计事件与异常信息仍保持脱敏，不受影响。

### 文档
- USAGE/数据库/部署指南补充 `--mask` 与 `--show-secret` 参数说明、旧版 `account list/show --mask` 用法；`-help`/`help db`/`help account` 同步提示；
- 修正发布说明中 `db list` 显示范围的表述，并归位 v0.4.2 构建校验段。

### 构建校验
- 版本：v0.4.2；pytest 138 passed；ruff 全绿；
- 产物 SHA256：d2d5b51d9f68d7badce1233077bdb3bd8101b901e0d7bb1e20526fae97f3dfa6

## SportRun Toolkit v0.4.1

### 修复（基于交互式 CLI 审计）
- 同一交互会话内执行 `creds` / `db active` / `config` 变更后，下一条跑步/状态命令会重新加载 runner 配置，避免沿用上一账号身份；
- 交互命令分词支持未加引号的 Windows 路径（保留反斜杠），SQL 引号正常；
- 入口统一非 TTY 输出 UTF-8，重定向/管道日志不再 GBK/UTF-8 混合；
- `-help`/`help`/`flows`/`guide`/未知命令不再无谓创建数据库；`shell -help` 直接显示帮助；
- `help db info` 等多词帮助会落到 `db` 帮助，不再报找不到；
- 修正 `run --auto` 与 `auto` 的说明：`auto` 按时间自动选择晨跑/健康跑/等待，`run --auto` 只做健康跑等待。

### 文档 / 发布
- README 精简为介绍、功能、安装、快速开始、常用命令、限制与许可；文档统一从 docs/README.md 索引进入；
- 发布包补齐索引文档与根目录实测结论，文档索引链接全部有效；
- 更新部署指南、使用手册、发布说明的交互式 CLI 用法。

### 验证
- pytest 全绿，ruff 全绿；
- 源码/exe 交互启动、无前缀命令、`-help`/`flows`、一次性兼容、Windows 路径导出、UTF-8 重定向均实测；
- 发布包 SHA256SUMS 校验通过。
### 构建校验
- 版本：v0.4.1；pytest 134 passed；ruff 全绿；
- 产物 SHA256：ddba76c9038a6f3168ad2bdb9b07898f9e23f3b343460c36f99fea1ce800f7ca
