"""路径解析：源码运行、冻结 exe 与测试注入共用的唯一布局定义。"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

__all__ = ['RuntimePaths', 'resolve_paths', 'project_root', 'ROOT']


@dataclass(frozen=True)
class RuntimePaths:
    """一次解析得到的只读资源位置与可变状态位置。

    这些路径只描述布局，不创建目录、不迁移文件。调用方应显式接收本对象，
    不要重新读取环境或从模块导入时的 ``ROOT`` 推断。
    """

    resource_root: Path
    state_root: Path
    config_dir: Path
    config_file: Path
    example_config_file: Path
    accounts_file: Path
    db_dir: Path
    backup_dir: Path
    work_dir: Path
    audit_file: Path
    audit_key_file: Path
    state_file: Path
    proxy_binding_file: Path

    @classmethod
    def from_roots(
        cls,
        resource_root: str | os.PathLike[str],
        *,
        state_root: str | os.PathLike[str] | None = None,
        db_dir: str | os.PathLike[str] | None = None,
    ) -> 'RuntimePaths':
        """由资源根与状态根派生兼容目录；不读取环境、不触碰磁盘。"""
        resource = Path(resource_root).expanduser().resolve()
        state = resource if state_root is None else Path(state_root).expanduser().resolve()
        database = (
            state / 'data' / 'db'
            if db_dir is None
            else Path(db_dir).expanduser().resolve()
        )
        config_dir = state / 'config'
        work_dir = state / 'work'
        return cls(
            resource_root=resource,
            state_root=state,
            config_dir=config_dir,
            config_file=config_dir / 'sportrun.json',
            example_config_file=resource / 'config' / 'sportrun.example.json',
            accounts_file=config_dir / 'accounts.json',
            db_dir=database,
            backup_dir=database.parent / 'db-backups',
            work_dir=work_dir,
            audit_file=work_dir / 'audit.jsonl',
            audit_key_file=work_dir / '.audit.key',
            state_file=work_dir / 'sportrun_state.json',
            proxy_binding_file=work_dir / 'proxy_binding.json',
        )


def _env_path(env: Mapping[str, str], name: str) -> Path | None:
    raw = env.get(name)
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    return Path(text).expanduser().resolve()


def resolve_paths(
    env: Mapping[str, str] | None = None,
    *,
    frozen: bool | None = None,
    executable: str | os.PathLike[str] | None = None,
    package_file: str | os.PathLike[str] | None = None,
) -> RuntimePaths:
    """在组合根解析路径；``env`` 缺省时读取 ``os.environ``。

    - ``SPORTRUN_ROOT`` 指定只读资源/程序根。
    - ``SPORTRUN_HOME`` 指定可变状态根；未设置时兼容地回退到资源根。
    - ``SPORTRUN_DB_DIR`` 是兼容的数据库目录覆盖；备份目录跟随数据库目录。
    """
    current_env = os.environ if env is None else env
    resource = _env_path(current_env, 'SPORTRUN_ROOT')
    if resource is None:
        is_frozen = bool(getattr(sys, 'frozen', False)) if frozen is None else bool(frozen)
        if is_frozen:
            exe = Path(sys.executable if executable is None else executable)
            resource = exe.expanduser().resolve().parent
        else:
            source = Path(__file__ if package_file is None else package_file)
            parents = source.expanduser().resolve().parents
            if len(parents) < 3:
                raise ValueError('无法从源码位置推导项目根目录')
            resource = parents[2]
    state = _env_path(current_env, 'SPORTRUN_HOME')
    database = _env_path(current_env, 'SPORTRUN_DB_DIR')
    return RuntimePaths.from_roots(resource, state_root=state, db_dir=database)


def project_root() -> Path:
    """兼容旧接口：返回只读资源根（可被 ``SPORTRUN_ROOT`` 覆盖）。"""
    return resolve_paths().resource_root


# 兼容已有导入方在模块导入时取快照的用法；新代码应显式接收 RuntimePaths。
ROOT = project_root()
