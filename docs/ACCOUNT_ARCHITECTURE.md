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

- canonical 账号设备档案存于 `accounts.extra.device_profiles`，每项记录 profile-id、精确 brand/model、UA、平台分类、目录条目、选项路径、硬件标识/地区、来源和验证时间；`active_device_profile_id` 指向当前条目。
- `accounts.extra.device` 仅保留为活动档案投影和旧账号迁移输入。运行时优先级为已验证活动档案 → legacy 覆盖 → 全局配置；新账号有 `device_setup_required=true` 时，`device.resolve_profile()` 在优先级之前直接阻止。
- WMPF/`creds sync`、`account discover`、`account set/import` 的新入库路径都标记固定解析；`db init` 以及 `db check --import-legacy`/`repair` 的 config 导入路径，对既无 verified 也无 legacy override 的账号同样标记固定解析，并保留 config 设备为 `legacy_device`（不自动生成 verified 档案）；已有 legacy override 的旧账号保持原语义。升级旧库时通过 `meta.legacy_device_state_version` 一次性补做该状态迁移，即使 legacy 源哈希未变也会执行。`device_profiles` 结构损坏或 verified 行缺字段时按 corrupt 状态 fail closed（标记 setup 必填），不会回退全局设备；切换账号允许先切换，但业务命令守卫在解析前失败关闭。账户 extra 非法 JSON 不会被当成“未设置”，也不会回退到全局设备。
- `device resolve` 只接受目录选项树并调用只读 `getHome`。`000000` 保存并清除 setup 标志；`000017` 才继续下一候选，最多 4 个；`000016`/其他业务码/非 JSON/5xx 立即停止，网络异常最多重试一次。
- `device use` 只能激活已存在的 verified 档案，不能手工创建或编辑字段。两个已验证设备后仍可只读验证，但结果会提示第三设备可能被服务端拒绝；删除本地条目不代表服务端槽位已重置。
- API 与 runner 都在网络请求前解析同一账号有效档案。账号或 DB 设备状态损坏时失败关闭，不能静默退回旧账号或全局设备快照。
- 旧 `repair device` 只允许对已有 brand/model 匹配的内部 UA 预设做本地一致性修复，不提供品牌/型号选择；对外设备入口统一是 `sportrun device`。
