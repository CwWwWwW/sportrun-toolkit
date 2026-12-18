# 使用手册（USAGE）

> 启动词：`sportrun`。进入界面后命令**不需要再写 sportrun 前缀**。
> 一次性执行：`sportrun <命令> [子命令] [选项]`。命令模板、旧写法对照、退出码与模板来源见 [CLI 参考](CLI.md)。

## 0. 进入 / 退出

```powershell
sportrun
```

进入后：

```text
help       命令列表（等价 --help / -help / -h / ?）
help db    查看 db 命令详情
flows      查看跨阶段操作流程
exit       退出（也可 quit / q / 退出）
```

命令写错不会退出界面；用法错误会以中文提示返回码与帮助入口。帮助/版本是纯输出路径，不会建库。

## 1. 首次使用 / 环境重建

```text
detect              检测全部对象（只读）
repair              修复可自动处理的问题
repair --yes        允许计划任务/日志清理等有副作用动作
bootstrap check     检查运行环境
bootstrap run       一键补齐依赖/WMPFDebugger/key（省略子命令=run）
init                首次配置向导（校区/配速/里程）
creds sync          检测当前微信凭据并录入/切换账号
```

推荐顺序：`init -> detect -> repair --yes -> db init -> creds sync -> run check -> run start`。

`detect/repair` 同时影响运行环境、账号凭据和数据库；修完后要再 `detect` 复核。

## 2. 日常跑步

```text
run check           检查时间窗/学期/跑道（可加 --mask 打码账号）
run start           立即执行健康跑
run auto            等待时间窗后自动执行（只做健康跑）
auto                按当前时间自动选择晨跑/健康跑/等待窗口
status              查看窗口、账号、审计、记录状态（可加 --mask）
verify compare      与服务端记录核对
```

晨跑：

```text
morning watch       值守；本人到现场刷卡后自动完成
morning test        只读探测，不创建记录
```

限制：晨跑必须本人在 07:00-07:45 刷校园卡，软件无法伪造；健康跑同一时段通常仅一次有效。旧写法 `run --check / --run / --auto`、`morning --watch`、`verify --compare` 继续兼容。

## 3. 账号数据库

数据库文件：`data/db/master.sqlite3`（canonical 单库）；首次运行自动创建，无物理分库。

```text
db init                              首次创建主库并迁移旧数据
db info                              单库概览
db check                             一致性检查并修复主库汇总
db list                              账号列表（默认完整 openid/userid）
db list --mask                       打码显示 openid/userid（--show-secret 兼容旧用法）
db show --account 别名               账号详情 + 状态 + 跑步记录（可加 --mask 打码）
db set --account 别名 --field k=v    修改一项或多项数据
group create 分组 / group add 账号 分组 / group move 账号 --from A --to B
db export --out data/backup.json / db import-json --in data/backup.json
db query --sql "SELECT ..."          只读 SQL 查询
db active --account 别名             切换当前账号
```

旧版账号命令（数据库会自动同步；默认完整，`account show/list --mask` 可打码）：`account show|list|set|use|import|delete`。

参数说明：账号信息默认完整显示；`db list`、`db show`、`account list/show`、`creds`、`status`、`run check`、`auto` 均可加 `--mask` 打码；`db list --show-secret` 为兼容旧参数（与 `--mask` 同给时以 `--mask` 为准）。日志与审计仍自动脱敏。

## 4. 多账号跑步

```text
db info
multi plan --accounts all
multi run --accounts 别名1,别名2 --yes
status
```

遍历逻辑就是循环调用现有跑步内核：每个账号开始前打印目标账号，等待你把 PC 微信手动切到该账号并按回车；程序校验当前微信 openid 一致后才调用 runner/morning。`--yes` 只跳过批次确认，仍会等待手动切换；非交互终端无法等待切换时会安全跳过。旧写法 `multi --task health --accounts all --dry-run` 继续兼容。

## 5. 迁移 / 备份

```text
db export --out data/backup.json
db import-json --in data/backup.json
db check
```

也可停止程序后直接复制 `data/db/`；建议先 `db export` 留 JSON 备份。

## 6. 维护 / 安全 / 清理

```text
detect / repair              环境与对象维护
privacy check                检查 ACL/日志/痕迹
privacy harden               收紧配置/账号文件权限
privacy scrub --days 14      脱敏并清理旧日志
opsec verify                 验证审计链
opsec purge                  清理本机痕迹（危险，确认后执行）
```

## 7. 排错

```text
status -> detect -> repair -> detect -> api smoke
db check
```

| 现象 | 处理 |
|---|---|
| 缺少凭据/key | `detect` 定位；`creds sync` 补微信凭据；`bootstrap check` 后 `bootstrap run` 重建 |
| 000012 有未结束跑步 | `detect api` 查看；按提示清理残留 |
| 微信身份不一致 | 人工把 PC 微信切到目标账号，再运行 |
| 数据库警告 | `db check`；迁移前先 `db export` |
| 计划任务不执行 | `detect tasks`；`repair tasks --yes` |

## 8. 一次性执行 / 脚本

所有交互命令都可在外部加 `sportrun` 前缀执行：

```powershell
sportrun db info
sportrun detect config db
sportrun run check
sportrun multi plan --accounts all
sportrun multi run --accounts all
sportrun help db
```

计划任务/脚本建议使用显式子命令（例如 `run auto`，或显式 `run start`），不要依赖裸启动的交互界面。数据库和日志默认在程序目录，可用 `SPORTRUN_DB_DIR` 重定向数据库。

更多：`help <命令>` / `<命令> --help`；退出码：0 成功、1 运行失败、2 用法错误、3 命令加载失败、130 中断。


## 账号/分组（v0.5+）

```
sportrun account discover --group default
sportrun group create my-group
sportrun group import master --to my-group
sportrun multi run --group my-group --yes
```

逻辑分组存主库，账号仍以 openid 为唯一主键；删除分组不会删除账号。


## v0.5 补充说明

- 读命令（db list/show/info/verify/query、group list/show、account list/show、multi plan）不触发 legacy 导入/对账；主库不存在时返回空结果或错误，不自动建库。首次打开旧 schema 会执行一次性 v3 迁移（迁移前备份）。
-

## 项目自有 Tor 严格转发

```text
sportrun tor provision --json
sportrun tor start --json
sportrun tor verify --json
sportrun tor status --json
sportrun tor test --json
```

- `config/sportrun.example.json` 默认 `require_tor=true`，当前运行配置也为 true。API、runner、设备解析、netcheck 和 OPSEC 显式使用严格 Tor；历史 `proxies` 即使非空也不会被严格业务请求采用。
- `tor provision` 从本地 bundle 或固定镜像下载 Tor Expert Bundle 15.0.26，并强制校验 SHA-256。只解包 `tor/` 与 `data/` 到 `work/tor`，不会把二进制或节点数据提交到仓库。
- 项目 SOCKS5 为 `127.0.0.1:19050`，control 为 `127.0.0.1:19051`；control 使用本地 32 字节 cookie，不开放远程 controller。
- `transport=auto` 依次尝试 direct、WebTunnel、Snowflake、obfs4；当前网络直连和 obfs4 被阻断，WebTunnel 可完成 bootstrap。项目仍以实际 `GETINFO status/bootstrap-phase=100` 和 circuit-established 为准。
- torrc 固定 `ExcludeExitNodes {cn},{hk},{mo},{tw}`。`tor verify` 再经 SOCKS 实际查询 GeoIP，结果保存 30 分钟；无法确认国家也按失败处理。
- API/runner 每次请求前校验 Tor 可执行文件与 torrc 哈希、bootstrap、circuit、端口和验证 TTL。任一失败直接抛出 `TorBridgeError`，不自动回退直连或任何旧代理。
- `work/tor` 是项目内的可迁移运行包；复制到新环境后运行 `tor start`。其中含本地 Tor 状态/cookie，必须保持 gitignore 与文件 ACL。
- `tor status` 只显示 transport、bootstrap、出口国家、验证时间和 bundle 哈希；`tor test` 只显示国家码、出口哈希和 HTTP 状态。

## 设备配置与 000017

- 新账号由 WMPF/`creds sync` 或 `account discover` 录入；系统自动写入 `device_setup_required=true`。交互终端固定进入 `sportrun device resolve --account <别名>`，非交互终端只返回下一步提示。
- 解析只使用版本化目录选项：平台 → 品牌 → 系列 → 营销机型 → 地区/版本 → 精确字段。没有品牌、型号、UA 自由文本，也没有 HAR/API 导入或未知设备恢复分支。
- iOS：`brand=iPhone`；普通硬件标识从“营销名<硬件标识>”开始，命中微信 28 项 `unknown<硬件标识>` 映射时先验证映射后的营销名，最终最多 4 个候选。iPhone Air (`iPhone18,4`) 的顺序是 `iPhone Air<iPhone18,4>`、`iPhone Air`、`iPhone18,4`、`unknown<iPhone18,4>`。
- Android：`model` 使用来源中的精确型号代码，营销名不会替代 `Build.MODEL`。MobileModels 的厂商归属和 Google 的零售品牌都不是运行时属性抓包，因此目录保存 1–4 个有证据边界的 `Build.BRAND` 候选，并由只读 `getHome` 确认；超过 4 个或无法形成有限候选时不可选。目录显示来源状态、地区/版本和精确型号，实际候选不超过 4 个时提供按目录顺序自动只读验证。HUAWEI/HONOR 的 Android 行明确标为“仅 Android 兼容路径”，不会冒充已验证的 HarmonyOS 原生 bridge 字段。
- HarmonyOS：共享 JS 逻辑中的 `HarmonyOS → OpenHarmonyOS` 只用于诊断；发往服务端的只有原生 `brand/model`。没有已验证原生字段的条目只保留在 deferred 数据中，不会出现在选择界面。
- UA 模板是统一的环境基线（Android 版本、Build ID、浏览器版本由模板生成），不会写入或冒充具体手机的真实 OS 版本；HarmonyOS 的 `OpenHarmonyOS` 改写作为候选诊断字段保存，不进入请求。
- `sportrun device list/show/use` 管理 canonical 账号 `accounts.extra.device_profiles`；已验证账号档案优先于旧 `accounts.extra.device` 和全局配置。`device use` 只能激活已验证档案。
- `sportrun device catalog list` 显示目录数量、版本、来源以及“来源候选/品牌候选/地区未知/OS 兼容性未知/deferred”分层；`src/sportrun/device_catalog/catalog_metadata.json` 记录数据源提交/哈希与过滤统计。两份公开快照都不能证明全市场、全地区 SKU 和运行中 OS 版本覆盖，因此来源条目数不等于已验证覆盖率；缺失或证据不足会保持不可选。
- 平板专营厂商、交互显示、企业话机和机顶盒等仅靠名称正则无法可靠识别的条目，由 `data/device_catalog/form_factor_overrides.json` 的版本化校正表显式移除；其审核日期、SHA-256、按原因删除数量和样本写入元数据，独立审计不会复用生成器的判断函数。
- `getHome` 是唯一验证请求：按 `userid/openid/brand` 签名后再附加 `model`。`000000` 保存并清除 setup 标志；`000017` 才进入下一候选（最多 4 个，间隔约 1.2 秒）；`000016`、其他业务码、非 JSON、5xx 立即停止；网络错误最多重试一次。
- 服务端只保留最先确认的设备记录。本地已有两个已验证设备时继续验证会给出第三设备可能失败的警告；本地不删除档案来假设服务端槽位已重置。
- 新账号解析完成前，`run/morning/multi/verify/api/net/auto/status` 等业务命令统一被阻止。旧账号的 legacy 全局设备字段只作为迁移输入，不能绕过新账号 setup 闸门。
