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

## 设备配置与 000017

- 全局设备默认来自 `config/sportrun.example.json`，真实值在 `config/sportrun.json` 覆盖。
- 某个账号常用设备不同：`sportrun account set ... --device-profile <预设名>`，或显式提供 `--device-brand/--device-model/--device-ua`；三项必须同时完整。
- `sportrun repair device` 只做可证明安全的 UA 修复，不会把未知设备自动改成 Xiaomi；无法匹配时只报告问题。
- `sportrun run check` / `multi` 遇到 `000017` 会明确显示“服务端设备配置/授权被拒”，停止当前操作、记录 server_feedback，且不自动重试/不自动改设备档案。
- `000017` 不是本地凭据错误，也不是可以靠刷新 UA 必然修复的问题；请核对账号真实绑定的手机设备。服务端内部判定字段未由本仓库确认。
