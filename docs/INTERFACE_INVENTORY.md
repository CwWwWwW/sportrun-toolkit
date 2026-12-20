# 通用模块接口清单

根据当前源码 AST 静态提取公开函数和类成员。签名说明参数形状，运行语义需结合测试核对。

## `paths.py`

- 类 `RuntimePaths`
  - 字段 `resource_root: Path`
  - 字段 `state_root: Path`
  - 字段 `config_dir: Path`
  - 字段 `config_file: Path`
  - 字段 `example_config_file: Path`
  - 字段 `accounts_file: Path`
  - 字段 `db_dir: Path`
  - 字段 `backup_dir: Path`
  - 字段 `work_dir: Path`
  - 字段 `audit_file: Path`
  - 字段 `audit_key_file: Path`
  - 字段 `state_file: Path`
  - 字段 `proxy_binding_file: Path`
  - `from_roots(cls, resource_root: str | os.PathLike[str], *, state_root: str | os.PathLike[str] | None=None, db_dir: str | os.PathLike[str] | None=None) -> 'RuntimePaths'`
- `resolve_paths(env: Mapping[str, str] | None=None, *, frozen: bool | None=None, executable: str | os.PathLike[str] | None=None, package_file: str | os.PathLike[str] | None=None) -> RuntimePaths`
- `project_root() -> Path`

## `config.py`

- 类 `ConfigError`
  - `__init__(self, message: str, *, path: str | os.PathLike[str] | None=None)`
- 类 `Config`
- `read_json_file(path: str | os.PathLike[str]) -> Any`
- `validate_settings(cfg: Mapping[str, Any]) -> list[str]`
- `load(path: str | os.PathLike[str] | None=None) -> Config`
- `load_strict(path: str | os.PathLike[str] | None=None) -> Config`
- `load_settings(path: str | os.PathLike[str] | None=None, *, runtime_paths: RuntimePaths | None=None) -> Config`
- `save_atomic(cfg: Mapping[str, Any], path: str | os.PathLike[str] | None=None, *, runtime_paths: RuntimePaths | None=None) -> Path`
- `save(cfg: Mapping[str, Any], path: str | os.PathLike[str] | None=None) -> Path`

## `errors.py`

- 类 `SportRunError`
- 类 `CommandError`
  - `__init__(self, message, exit_code=EXIT_FAIL)`
- 类 `UsageError`
  - `__init__(self, message)`
- 类 `LiveOperationDisabled`
  - `__init__(self, capability, message=None)`
- `public_message(exc)`
- `system_exit_code(exc)`

## `cli_parser.py`

- `option_region(tokens)`
- `find_help_index(tokens, value_options, help_tokens)`
- `friendly_prog(prog)`
- `friendly_argparse_message(message)`
- `friendly_hint(prog)`
- `friendly_argparse()`

## `cli_runtime.py`

- 类 `CommandPlan`
  - 字段 `kind: str`
  - 字段 `argv: tuple[str, ...]`
  - 字段 `command: str`
  - 字段 `args: tuple[str, ...]`
  - 字段 `auto_argv: tuple[str, ...]`
  - 字段 `help_target: str`
  - 字段 `version_detail: bool`
  - 字段 `error_kind: str`
  - 字段 `message: str`
  - 字段 `exit_code: int`
  - 字段 `read_only: bool`
  - 字段 `business_gate: bool`
  - 字段 `device_probe: bool`
  - 字段 `startup_apply: bool`
- `normalize_argv(argv)`
- `requires_business_gate(cmd: str, rest: list[str]) -> bool`
- `resolve_request(argv) -> CommandPlan`
- `exit_code(exc)`
- `print_usage_error(command, message)`
- `emit_gate_failure(exc, rest)`
- `check_device_gate()`
- `run_startup_preflight(apply=True)`
- `refresh_runner_config()`
- `execute_plan(plan: CommandPlan, startup=True)`
- `dispatch(argv, startup=True)`

## `shell_ui.py`

- `split_line(line)`
- `hint(tokens, rc)`
- `run_session(argv=None, startup=True, execute=None, *, banner_fn=None, context_fn=None, split_fn=None, hint_fn=None)`

## `shell_context.py`

- `interactive_preflight(startup_preflight)`
- `banner()`
- `context()`

## `storage/__init__.py`

- 类 `StoragePaths`
  - 字段 `db_dir: Path`
  - 字段 `master_path: Path`
  - 字段 `backup_dir: Path`
  - `from_db_dir(cls, db_dir)`
  - `from_master(cls, master_path)`
- 重导出：`backup_snapshot`、`connect_database`、`connect_raw`、`connect_readonly`、`schema_ready`、`schema_status`、`transaction`

## `storage/connection.py`

- `connect_raw(path, timeout=15)`
- `connect_readonly(path, timeout=5)`
- `connect_database(path, *, state='ready', initializer=None, timeout=15, enable_wal=True)`

## `storage/schema.py`

- `schema_status(path, expected_version, *, readiness=None, readonly_connect=connect_readonly)`
- `schema_ready(conn, expected_version, required_tables)`

## `storage/transaction.py`

- `transaction(conn, *, immediate=True)`

## `storage/backup.py`

- `backup_snapshot(source, target, *, readonly_connect=connect_readonly, integrity_check=True)`

## `application/planning.py`

- `minute_of_day(ts=None)`
- `in_morning_window(ts=None)`
- `in_health_window(ts=None)`
- `fmt_windows(ts=None)`
- `parse_pace(text)`
- `plan_duration(pace_s_per_km, target_km, min_time, max_time, mileage_target=None)`
- `window_state(dt=None)`

## `application/batch.py`

- `find_account(rows, key)`
- `select_accounts(rows, spec)`
- `validate_run_parameters(campus, pace_s_per_km, km, campuses)`

## `application/results.py`

- 类 `AccountSelection`
  - 字段 `openids: tuple[str, ...]`
  - 字段 `unknown: tuple[str, ...]`
  - 字段 `source: str`
- 类 `BatchPlan`
  - 字段 `task: str`
  - 字段 `campus: str`
  - 字段 `pace_s_per_km: int`
  - 字段 `km: float`
  - 字段 `accounts: tuple[str, ...]`
  - 字段 `dry_run: bool`
  - 字段 `notes: tuple[str, ...]`
- 类 `StatusReport`
  - 字段 `window: str`
  - 字段 `next_window: str`
  - 字段 `account_count: int`
  - 字段 `warnings: tuple[str, ...]`

## `application/status.py`

- `build_status_report(now=None, *, account_count=0, config=None, profile_issues=(), audit_ok=True)`

## `redaction.py`

- `mask_text(s)`
- `redact_obj(obj, depth=0)`
- `redact_json(data)`

## `privacy.py`

- `decode_bytes(data)`
- `run_text(cmd, timeout=30, cwd=None)`
- `mask_text(s)`
- `redact_obj(obj, depth=0)`
- `redact_json(data)`
- `rotate_log(path, max_bytes=2000000, keep=1)`
- `scrub_file(path)`
- `scrub_logs(days=14)`
- `harden_config(path=None)`
- `clear_clipboard()`
- `check()`
- `main(argv=None)`
