# 账号/分组/执行状态架构（单库 v3）

## 1. 唯一存储

- canonical 数据库：data/db/master.sqlite3。
- 账号身份、逻辑分组、成员关系、tombstone、服务端反馈、历史诊断、schema meta 全部在这一个 SQLite。
- 不存在物理分库、分库注册表或分库路径路由；旧 data/db/accounts/ 文件不参与运行。
- 备份：data/db-backups/（跟随 SPORTRUN_DB_DIR，gitignored）。

## 2. 身份与生命周期

- accounts.openid 是主键；userid 是普通字段；alias 不得遮蔽 openid。
- accounts.status：active / archived；枚举默认仅 active。
- accounts.active 只表示当前凭据指针，不是执行选择条件。
- 删除写 tombstones 并移除 accounts；注册/导入默认不复活；历史 runs/account_daily/artifacts/server_feedback 保留。

## 3. 分组

- account_groups + group_members，均为 canonical DB 内逻辑关系。
- 一个账号可属多个分组；group add/remove 只改成员；group move 只移除源组；group delete 不删除账号。
- 未知分组显式报错；重复成员插入幂等。

## 4. 唯一账号枚举

db.enumerate_accounts(group=None, include_archived=False) 是唯一选择服务：
- 无 group：全部 active canonical 账号，按 openid 排序；
- 有 group：该组 active 成员，按 openid 排序；
- 未知 group：抛 ValueError；
- 排除 archived、tombstone、非法 openid；
- 不读 config/accounts.json、本地 state、today_done、account_daily、runs、active。

所有批量入口（multi、account list、group 展示）共享该服务/规则。

## 5. 执行

- multi 在批次开始解析一次账号列表并冻结；runner 只执行该列表，不再过滤/换库/重载账号源。
- 账号切换走 db.switch_account（config + accounts.json + DB active），但不改变分组选择。
- 本地执行历史仅诊断；真实服务端反馈写 server_feedback，retcode 字符串保留前导零；无响应/异常不伪造。
- 跳过仅来自运行失败、用户手动跳过、服务端失败反馈。

## 6. 微信发现

复用 credentials.detect_current_credential（wx.login + authLogin）；account discover 完成身份校验 -> canonical 注册（幂等/冲突报告）-> 可选分组 -> 可选 config 同步。无 staging DB/临时表/物理分库。

## 7. Schema 与迁移

- schema v3：单库、无 subdbs 表、无 accounts.subdb、无 enabled 重叠生命周期字段。
- 打开旧库先只读判断版本，迁移前 SQLite backup；DROP 旧 subdb 表/列；保留 master canonical 数据。
- 不自动合并旧物理分库；旧文件保留但忽略。
- 导入旧 bundle 只取 master 部分并 warning；拒绝未来版本。

## 8. CLI 命令所有权

| 命令 | 职责 |
|---|---|
| account | canonical 账号生命周期、发现、列表、切换、归档/删除 |
| group | 逻辑分组与成员关系 |
| db | 初始化/健康、备份、导入导出、对账 |
| multi | 用唯一枚举服务选择账号并循环调用 runner/morning |
| run/morning | 单账号执行 |

## 9. 读命令

db info/list/show/verify/query、group list/show、account list/show、multi plan 不触发 legacy 导入/对账；主库不存在时返回空结果或明确错误，不自动建库。首次打开旧 schema 会执行一次受备份保护的 schema 迁移。

## 10. 设备配置与账号隔离

- 设备字段（brand/model/UA）只有一个默认来源：`config/sportrun.example.json` 提供文档默认值，`config/sportrun.json` 覆盖；运行时统一由 `device.resolve_profile()` 解析，API 与 runner 不再各自写死。
- 账号级设备覆盖存放在 canonical DB 的 `accounts.extra.device`：字段必须同时完整（brand/model/ua）并通过校验；不完整时显式报错，不会与全局值静默拼接。
- 切换账号只替换账号身份投影（openid/userid/schoolId），不修改全局设备配置；`db.switch_account` 在写入前验证有效设备配置，并刷新已导入的 runner 快照。
- 在合并 example 文档默认值之后，设备配置仍非法/缺失时，runner 在发起任何网络请求前失败（`config_invalid`），不会使用旧账号或旧设备快照；若 example 也被移除，缺失即显式失败。
- 服务端 `000017` 只作为真实业务反馈记录和展示；不自动重试、不自动轮换设备档案、不把账号永久排除出枚举。服务端内部设备校验规则不由本仓库臆测。
