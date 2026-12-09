## SportRun Toolkit v0.3.0（CLI + 多账号数据库）

### 新增：账号数据库系统
- 主库 data/db/master.sqlite3 + 每账号独立分库；首次运行自动创建主库，不自动删除；
- 新账号自动建分库、记录创建日期并汇总主库；主库 openid 去重；
- 完整命令：db init/info/check/list/show/set/create/rename/transfer/import/export/import-json/query/active；
- 支持多字段增删改查、指定字段转移、分库重命名、JSON 导出导入迁移（含 tombstones/artifacts/daily 全表）；
- 启动一致性检查（正常命令修复；detect/help 只读）；历史 state/run 产物自动归因回填；删除账号墓碑防复活；
- 多账号集中执行：sportrun multi（自动检测、单个/多个/全部、微信身份闸门、000005/刷卡/窗口分类、批次锁、恢复原账号、退出码契约）。

### 变更：只保留 CLI
- 删除 webui/gui/launcher/server_view/proxy_help 与浏览器界面；
- 修复统一为 sportrun repair [target]，检测统一为 sportrun detect [target]；无 target=全部；兼容 -repair/-detect 与 --config 目标写法；
- 支持 --json（纯 JSON）、--dry-run、--force、--offline、--target；有副作用修复需 --yes；
- 发布 exe 改为控制台程序，并附 sportrun.cmd / exe 版计划任务脚本。

### 验证
- pytest：122 passed；ruff 全过；
- 真实 CLI/exe：db init/list/check、detect/repair、multi dry-run、身份不可用 exit 5；
- 真实 DB：主/分库一致、12-09 run 已归因回填；导出导入 roundtrip、tombstone、只读 query、active 唯一测试通过。

### 说明
- 数据库文件默认不入库/不进发布包；可用 SPORTRUN_DB_DIR 重定向；
- 跨账号真实跑步仍需人工切换 PC 微信登录（程序会校验身份并拒绝错配）。
