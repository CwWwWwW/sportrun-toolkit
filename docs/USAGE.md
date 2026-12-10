# 使用手册（USAGE）

> 启动词：`sportrun`。进入界面后，后续命令**不再携带 sportrun 前缀**。
> 外部一次性执行仍兼容：`sportrun db info`、`sportrun detect`。

## 0. 进入 / 退出

```powershell
sportrun
```

进入后：

```text
-help      分级命令菜单
help db    查看 db 命令详情
flows      查看跨阶段操作流程
exit       退出
```

命令写错不会退出界面；会提示返回码和帮助入口。

## 1. 首次使用 / 环境重建

```text
detect              检测全部对象（只读）
repair              修复可自动处理的问题
repair --yes        允许计划任务/日志清理等有副作用动作
bootstrap --check   检查运行环境
bootstrap           一键补齐依赖/WMPFDebugger/key
init                首次配置向导（校区/配速/里程）
```

推荐顺序：

```text
detect -> repair -> db init -> creds -> run --check -> run --run
```

跨阶段说明：`detect/repair` 同时影响运行环境、账号凭据和数据库；修完后要再 `detect` 复核。

## 2. 日常跑步

```text
run --check         检查时间窗/学期/跑道（可加 --mask 打码账号）
run --run           立即执行健康跑
run --auto          健康跑等待窗口模式（只做健康跑）
auto                按当前时间自动选择晨跑/健康跑/等待窗口
status              查看窗口、账号、审计、记录状态（可加 --mask 打码账号）
verify --compare    与服务端记录核对
```

晨跑：

```text
morning --watch     值守；本人到现场刷卡后自动完成
```

限制：晨跑必须本人在 07:00-07:45 刷校园卡，软件无法伪造；健康跑同一时段通常仅一次有效。

## 3. 账号数据库

数据库文件：`data/db/master.sqlite3`，分库在 `data/db/accounts/`；首次运行自动创建。

```text
db init                              首次创建主库并迁移旧数据
db info                              主库/分库概览
db check                             一致性检查并修复主库汇总
db list                              账号列表（默认完整 openid/userid）
db list --mask                       打码显示 openid/userid（--show-secret 兼容旧用法）
db subdbs                            列出分库
db show --account 别名               账号详情 + 状态 + 跑步记录（可加 --mask 打码）
```

旧版账号列表/详情（数据库会自动同步；默认完整显示 openid/userid）：

```text
account show                         当前账号（默认完整）
account show --mask                  打码显示 openid/userid
account list                         已保存账号列表（默认完整）
account list --mask                  打码显示 openid/userid
```

参数说明：账号信息默认完整显示；`db list`、`db show`、`account list/show`、`creds`、`status`、`run --check` 均可加 `--mask` 打码；`db list --show-secret` 为兼容旧参数（默认已完整，与 `--mask` 同时给出时以 `--mask` 为准）。日志与审计仍自动脱敏。

修改一项或多项：

```text
db set --account 别名 --field alias=新名 --field status.enabled=0
```

创建/重命名分库：

```text
db create --name 新分库
db rename --old 旧名 --new 新名
```

转移/导入（可指定字段）：

```text
db transfer --account 别名 --from 源库 --to 目标库
db transfer --account 别名 --from 源库 --to 目标库 --field alias --field note
db import --from master --to 目标库 --account 别名1,别名2
```

查询/切号：

```text
db query --db master --sql "SELECT openid,alias,enabled FROM accounts"
db active --account 别名
```

## 4. 多账号跑步

```text
db info
multi --task health --accounts all --dry-run
multi --task health --accounts 别名1,别名2 --yes
status
```

程序会校验当前 PC 微信 openid 与目标账号：不一致时跳过或提示人工切换微信。程序无法自动切换 PC 微信登录。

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
privacy --check              检查 ACL/日志/痕迹
privacy --harden             收紧配置/账号文件权限
privacy --scrub --days 14    脱敏并清理旧日志
opsec --audit-verify         验证审计链
opsec --purge                清理本机痕迹（危险，确认后执行）
```

## 7. 排错

```text
status -> detect -> repair -> detect -> api --smoke
db check
```

常见问题：

| 现象 | 处理 |
|---|---|
| 缺少凭据/key | `detect` 定位；`creds` 补微信凭据；`bootstrap` 重建 |
| 000012 有未结束跑步 | `detect api` 查看；按提示清理残留 |
| 微信身份不一致 | 人工把 PC 微信切到目标账号，再运行 |
| 数据库警告 | `db check`；迁移前先 `db export` |
| 计划任务不执行 | `detect tasks`；`repair tasks --yes` |

## 8. 一次性执行 / 脚本

所有交互命令都可在外部加 `sportrun` 前缀执行：

```powershell
sportrun db info
sportrun detect config db
sportrun run --check
sportrun multi --task health --accounts all --dry-run
```

计划任务/脚本建议使用显式命令（例如 `run --auto`），不要依赖裸启动的交互界面。数据库和日志默认在程序目录，可用 `SPORTRUN_DB_DIR` 重定向数据库。

更多：`db --help`、`detect --help`、`repair --help`；跨阶段流程输入 `flows`。