# 通用 SQLite 存储原语（`sportrun.storage`）

`sportrun.storage` 只依赖 Python 标准库，不知道账号、分组、设备或外部适配器。所有文件路径由调用方显式传入，不读取环境变量，也不定义默认主库。

## 模块

- `storage.StoragePaths`：`db_dir/master_path/backup_dir` 的显式路径值对象；`from_db_dir`、`from_master` 只做路径推导。
- `storage.connection`：`connect_raw(path)`、`connect_readonly(path)`、`connect_database(path, state=..., initializer=...)`。
- `storage.schema`：`schema_status(path, expected_version, readiness=...)` 只读返回 `new/needs_migration/ready`；`schema_ready(conn, expected_version, required_tables)` 是无 DDL 的就绪检查。
- `storage.transaction`：`transaction(conn, immediate=True)`，成功 commit、异常 rollback；commit 抛错时显式 rollback 后重抛原错，rollback 也失败则抛出含 commit/rollback 类型的 `RuntimeError`。
- `storage.backup`：`backup_snapshot(source, target)` 先写目标同目录临时文件，SQLite backup 后 `integrity_check`，成功才原子替换；失败只清理临时文件，保留已有目标。

## db.py 分层

- `db.py` 继续保有 `DB_DIR`、`MASTER_PATH`、`BACKUP_DIR`、schema DDL/迁移与所有业务 API；默认路径仍在每次调用时从 `db` 模块全局解析。
- `db._connect_raw/_ro_connect/_schema_status/_schema_ready` 保留为即时委托；领域迁移就绪条件（`subdbs` 不存在且 `groups_migrated=1`）和 monkeypatch 接缝留在 `db`。
- `ensure_master()` 仍按原顺序做预检、迁移前备份、初始化/迁移、WAL；`_migrate_schema_inner` 领域 SQL 未下沉。
- `db.backup_database(out=None)` 恢复基线的 JSON 导出默认契约：默认输出 `BACKUP_DIR/db-*.json`，返回 `backup/exists/size`；导出用目标同目录临时 JSON + fsync + `os.replace`，失败不覆盖已有目标。显式 SQLite 一致性快照通过 `storage.backup_snapshot(source, target)` 使用，不再与 JSON 备份混淆。
- `db._connect(path)` 继续支持显式路径；存储层自身不依赖 `db.MASTER_PATH`。

## 约束

这是通用 SQLite 原语层，不改变 schema、不新增领域写入、不触碰外部网络。领域迁移、删除/回收站、导入与一致性检查仍在 `db.py`。
