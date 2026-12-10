# 账号/分组/任务状态架构（v0.5）

## 1. 物理存储

- **主库** `data/db/master.sqlite3`：canonical 账号身份、逻辑分组、tombstone、执行反馈/历史汇总。
- **分库** `data/db/accounts/sub-*.sqlite3`：账号数据物理分区（账号行/状态/runs/artifacts 的数据副本）。
- **备份** `data/db-backups/`：迁移前 SQLite 快照、删除前文件备份、JSON 导出；跟随 `SPORTRUN_DB_DIR`，gitignored。

所有权：

- 主库 `accounts` 是身份唯一事实源；`subdbs` 只是物理数据位置。
- 分库不得独立决定“账号是否存在/属于哪个分组”；发现分库中主库没有的账号时，对账负责补录（校验 openid、tombstone）。
- 旧 `db create/rename/transfer/import` 仍是物理分库兼容命令，不是新逻辑分组语义。

## 2. Schema v2

主库新增：

- `account_groups(name PK, note, created_at, updated_at, is_default)`
- `group_members(group_name, openid, added_at, source, PRIMARY KEY(group_name, openid))`
- `server_feedback(openid, task, retcode TEXT, retmsg, detail_id, attempt_ts, raw)`
- 既有 `accounts(openid PK, userid, ...)`、`tombstones(openid PK)`。

一个账号可属于多个逻辑分组；`subdbs` 与 `group_members` 是两套不同概念。

## 3. 注册/切换

### register_account

```
validate openid
tombstone? -> 拒绝（显式 resurrect 才清）
master 存在? -> 复用；userid 冲突显式报告，不静默覆盖
不存在? -> 物理落库 + 主库 canonical 行
幂等加入目标分组（默认 default）
返回 structured result
```

所有发现路径（`account discover`、`creds sync`、`account set`、legacy 显式导入）使用/兼容同一注册逻辑；`db.ensure_account` 是兼容入口。

### switch_account

一次完成：

- config `config/sportrun.json`（openid/userid/schoolId）
- `config/accounts.json` active（若存在）
- DB `accounts.active`（主库/分库）
- `runner.reload_config()`

## 4. 分组语义

- `group create`：创建空分组，不建物理分库。
- `group add/remove`：只改成员关系。
- `group import SOURCE --to DEST`：导入 master 或某分组的成员，保留源成员关系；重复幂等。
- `group move ACCOUNT --from A --to B`：只移除 A 的成员关系，不删除账号，不影响其他分组。
- `group delete`：只删分组和成员关系，不删除 canonical 账号。
- `db reconcile`：修复悬空成员、把无分组账号放入 default；不改 canonical openid，不复活 tombstone。

## 5. 任务状态与执行判定

- 执行入口：`runner.do_run`、`morning.attempt_run`，由 `multi` 循环调用。
- 本地 `runs/account_daily/status/work state` 不再参与“是否执行”的判定；没有 `today_done`/enabled 自动跳过。
- 跳过原因仅：
  1. 运行失败/异常；
  2. 用户手动跳过；
  3. 服务端真实失败反馈（例如 `000005`）。
- `server_feedback.retcode` 是 TEXT，保留前导零；无响应/超时不写入伪造 retcode。
- 账号发现/窗口/环境失败是 precondition 错误，不能伪装成服务端完成。

## 6. 迁移/恢复

- schema v2 迁移在首次打开旧库时执行一次；迁移前 SQLite backup。
- v1 导出包导入后自动为无组账号补 default。
- import 拒绝高于当前程序 `schema_version` 的包。
- 删除账号写 tombstone 并保历史；import/legacy/对账默认不复活。
- 整库删除两阶段（trash）并备份所有将删除文件。

## 7. CLI 命令所有权

| 命令 | 职责 |
|---|---|
| `account` | canonical 账号身份：list/show/discover/set/use/import/delete |
| `group` | 分组与成员关系 |
| `db` | 初始化/健康/备份/对账；旧分库管理兼容 |
| `multi` | 按 master/分组枚举账号并循环调用 runner/morning |
| `run`/`morning` | 单账号任务执行 |


## v0.5 补充说明

- 读命令（db list/show/info/subdbs/verify/query、group list/show、account list/show、multi plan）不触发 legacy 导入/对账；主库不存在时返回空结果或错误，不自动建库。首次打开 v1 旧库仍会执行一次性 schema v2 迁移（迁移前备份）。
- 旧版 db create/rename/transfer/import 是物理分库兼容命令；其中 db transfer --field 仍是非事务兼容语义，不保证部分字段/运行记录一致；新流程请使用 group move/group import。
