import json
import math
import os
import stat
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace

import pytest

from sportrun import config, paths


def _resource_root(tmp_path, example=None):
    resource = tmp_path / 'resource'
    (resource / 'config').mkdir(parents=True)
    data = example if example is not None else {
        'api': 'https://example.invalid',
        'datakey': '',
        'linekey': '',
        'openid': '',
        'userid': '',
        'km': 1.5,
        'campus': {'a': {'areaNo': 'A1', 'latitude': '1.0', 'longitude': '2.0'}},
        'example_only': True,
    }
    (resource / 'config' / 'sportrun.example.json').write_text(
        json.dumps(data), encoding='utf-8',
    )
    return resource


def test_resolve_paths_keeps_compatible_layout_and_db_override(tmp_path):
    resource = _resource_root(tmp_path)
    database = tmp_path / 'custom-db' / 'nested'
    layout = paths.resolve_paths({
        'SPORTRUN_ROOT': str(resource),
        'SPORTRUN_DB_DIR': str(database),
    })

    assert layout.resource_root == resource.resolve()
    assert layout.state_root == resource.resolve()
    assert layout.config_file == resource.resolve() / 'config' / 'sportrun.json'
    assert layout.example_config_file == resource.resolve() / 'config' / 'sportrun.example.json'
    assert layout.accounts_file == resource.resolve() / 'config' / 'accounts.json'
    assert layout.db_dir == database.resolve()
    assert layout.backup_dir == database.resolve().parent / 'db-backups'
    assert layout.work_dir == resource.resolve() / 'work'
    assert layout.audit_file == layout.work_dir / 'audit.jsonl'
    assert layout.audit_key_file == layout.work_dir / '.audit.key'
    assert layout.state_file == layout.work_dir / 'sportrun_state.json'
    assert layout.proxy_binding_file == layout.work_dir / 'proxy_binding.json'


def test_resolve_paths_separates_state_home_from_readonly_resources(tmp_path):
    resource = _resource_root(tmp_path)
    state = tmp_path / 'state'
    layout = paths.resolve_paths({
        'SPORTRUN_ROOT': str(resource),
        'SPORTRUN_HOME': str(state),
    })

    assert layout.resource_root == resource.resolve()
    assert layout.state_root == state.resolve()
    assert layout.config_file == state.resolve() / 'config' / 'sportrun.json'
    assert layout.example_config_file == resource.resolve() / 'config' / 'sportrun.example.json'
    assert layout.db_dir == state.resolve() / 'data' / 'db'
    assert layout.backup_dir == state.resolve() / 'data' / 'db-backups'
    assert layout.work_dir == state.resolve() / 'work'


def test_resolve_paths_frozen_and_source_fallbacks_are_pure(tmp_path):
    exe = tmp_path / 'portable' / 'sportrun.exe'
    exe.parent.mkdir()
    frozen = paths.resolve_paths({}, frozen=True, executable=exe)
    assert frozen.resource_root == exe.parent.resolve()
    assert frozen.state_root == frozen.resource_root

    source = tmp_path / 'repo' / 'src' / 'sportrun' / 'paths.py'
    from_source = paths.resolve_paths({}, frozen=False, package_file=source)
    assert from_source.resource_root == (tmp_path / 'repo').resolve()
    with pytest.raises(FrozenInstanceError):
        from_source.state_root = tmp_path


def test_resolve_paths_resolves_relative_overrides_and_ignores_blank(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    layout = paths.resolve_paths({
        'SPORTRUN_ROOT': 'relative-resource',
        'SPORTRUN_HOME': 'relative-state',
        'SPORTRUN_DB_DIR': 'relative-db',
    })
    assert layout.resource_root == (tmp_path / 'relative-resource').resolve()
    assert layout.state_root == (tmp_path / 'relative-state').resolve()
    assert layout.db_dir == (tmp_path / 'relative-db').resolve()
    assert layout.config_file == layout.state_root / 'config' / 'sportrun.json'

    blank = paths.resolve_paths({
        'SPORTRUN_ROOT': str(tmp_path / 'resource'),
        'SPORTRUN_HOME': '   ',
    })
    assert blank.state_root == blank.resource_root
    assert blank.db_dir == blank.resource_root / 'data' / 'db'


def test_resolve_paths_keeps_resource_state_and_db_overrides_independent(tmp_path):
    resource = _resource_root(tmp_path)
    state = tmp_path / 'state'
    database = tmp_path / 'custom-db' / 'nested'
    layout = paths.resolve_paths({
        'SPORTRUN_ROOT': str(resource),
        'SPORTRUN_HOME': str(state),
        'SPORTRUN_DB_DIR': str(database),
    })

    assert layout.resource_root == resource.resolve()
    assert layout.example_config_file == resource.resolve() / 'config' / 'sportrun.example.json'
    assert layout.state_root == state.resolve()
    assert layout.config_dir == state.resolve() / 'config'
    assert layout.work_dir == state.resolve() / 'work'
    assert layout.db_dir == database.resolve()
    assert layout.backup_dir == database.resolve().parent / 'db-backups'


def test_load_settings_uses_injected_layout_and_preserves_unknown_fields(tmp_path):
    resource = _resource_root(tmp_path)
    state = tmp_path / 'state'
    target = state / 'config' / 'sportrun.json'
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps({
        'km': 2.25,
        'unknown': {'keep': ['this', 2]},
        'campus': {'b': {'areaNo': 'B2'}},
    }), encoding='utf-8')
    layout = paths.RuntimePaths.from_roots(resource, state_root=state)

    cfg = config.load_settings(runtime_paths=layout)

    assert isinstance(cfg, config.Config)
    assert cfg['api'] == 'https://example.invalid'
    assert cfg['example_only'] is True
    assert cfg['km'] == 2.25
    assert cfg['unknown'] == {'keep': ['this', 2]}
    assert cfg['campus'] == {'b': {'areaNo': 'B2'}}
    assert config.validate_settings(cfg) == []

    config.save_atomic(cfg, runtime_paths=layout)
    saved = json.loads(target.read_text(encoding='utf-8'))
    assert saved['unknown'] == {'keep': ['this', 2]}
    assert saved['km'] == 2.25
    assert not (resource / 'config' / 'sportrun.json').exists()


def test_load_settings_default_layout_tracks_environment_without_reload(
    tmp_path, monkeypatch,
):
    resource = _resource_root(tmp_path)
    state = tmp_path / 'state'
    target = state / 'config' / 'sportrun.json'
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps({'km': 3.0}), encoding='utf-8')
    monkeypatch.setenv('SPORTRUN_ROOT', str(resource))
    monkeypatch.setenv('SPORTRUN_HOME', str(state))
    monkeypatch.delenv('SPORTRUN_DB_DIR', raising=False)

    cfg = config.load_settings()

    assert cfg['km'] == 3.0
    assert cfg['api'] == 'https://example.invalid'


def test_load_settings_missing_target_uses_example_but_missing_example_fails(tmp_path):
    resource = _resource_root(tmp_path)
    state = tmp_path / 'state'
    layout = paths.RuntimePaths.from_roots(resource, state_root=state)
    cfg = config.load_settings(runtime_paths=layout)
    assert cfg['km'] == 1.5
    assert cfg['example_only'] is True

    missing = paths.RuntimePaths.from_roots(tmp_path / 'empty-resource', state_root=state)
    with pytest.raises(config.ConfigError) as excinfo:
        config.load_settings(runtime_paths=missing)
    assert '示例配置' in str(excinfo.value)


def test_load_settings_rejects_bad_root_and_types_without_echoing_values(tmp_path):
    resource = _resource_root(tmp_path)
    state = tmp_path / 'state'
    target = state / 'config' / 'sportrun.json'
    target.parent.mkdir(parents=True)
    layout = paths.RuntimePaths.from_roots(resource, state_root=state)
    sentinel = 'sentinel-DO-NOT-LEAK-9031'

    target.write_text('{"datakey":"%s",' % sentinel, encoding='utf-8')
    with pytest.raises(config.ConfigError) as excinfo:
        config.load_settings(runtime_paths=layout)
    assert sentinel not in str(excinfo.value)
    assert excinfo.value.path == target

    target.write_text(json.dumps({'km': sentinel}), encoding='utf-8')
    with pytest.raises(config.ConfigError) as excinfo:
        config.load_settings(runtime_paths=layout)
    assert 'km' in str(excinfo.value)
    assert sentinel not in str(excinfo.value)

    target.write_text(json.dumps([sentinel]), encoding='utf-8')
    with pytest.raises(config.ConfigError) as excinfo:
        config.load_settings(runtime_paths=layout)
    assert '根必须是 JSON 对象' in str(excinfo.value)
    assert sentinel not in str(excinfo.value)


def test_load_settings_wraps_directory_read_error(tmp_path):
    resource = _resource_root(tmp_path)
    state = tmp_path / 'state'
    target = state / 'config' / 'sportrun.json'
    target.mkdir(parents=True)
    layout = paths.RuntimePaths.from_roots(resource, state_root=state)

    with pytest.raises(config.ConfigError) as excinfo:
        config.load_settings(runtime_paths=layout)
    assert excinfo.value.path == target
    assert 'IsADirectoryError' in str(excinfo.value) or 'PermissionError' in str(excinfo.value)


def test_validate_settings_reports_field_names_not_values(tmp_path):
    invalid = {
        'api': 7,
        'km': 'sentinel-value',
        'stealth': 'sentinel-stealth',
        'campus': {
            'a': {
                'areaNo': 3,
                'latitude': True,
                'longitude': ['not-a-scalar-sentinel'],
            },
        },
    }
    issues = config.validate_settings(invalid)
    rendered = ' '.join(issues)
    for field in ('api', 'km', 'stealth', 'campus.a.areaNo',
                  'campus.a.latitude', 'campus.a.longitude'):
        assert field in rendered
    assert 'sentinel' not in rendered
    assert config.validate_settings({'km': float('nan')}) == ['km 应为有限数字']
    assert config.validate_settings({'api': 'https://example.invalid'}) == []


def test_validate_settings_handles_huge_integers_without_overflow():
    huge = 10 ** 400
    assert config.validate_settings({'km': huge}) == ['km 应为有限数字']
    issues = config.validate_settings({
        'campus': {'a': {'latitude': huge, 'longitude': -huge}},
    })
    assert issues == [
        'campus.a.latitude 应为字符串或有限数字',
        'campus.a.longitude 应为字符串或有限数字',
    ]
    assert str(huge) not in ' '.join(issues)


@pytest.mark.parametrize('payload, field', [
    ('{"km": %d}' % (10 ** 400), 'km'),
    ('{"campus": {"a": {"latitude": %d}}}' % (10 ** 400), 'campus.a.latitude'),
    ('{"campus": {"a": {"longitude": %d}}}' % (-(10 ** 400)), 'campus.a.longitude'),
], ids=['km', 'campus-latitude', 'campus-longitude'])
def test_load_settings_reports_huge_integer_as_config_error_without_echoing_value(
    tmp_path, payload, field,
):
    resource = _resource_root(tmp_path)
    layout = paths.RuntimePaths.from_roots(resource, state_root=tmp_path / 'state')
    target = layout.config_file
    target.parent.mkdir(parents=True)
    target.write_text(payload, encoding='utf-8')
    huge = 10 ** 400

    with pytest.raises(config.ConfigError) as excinfo:
        config.load_settings(runtime_paths=layout)

    text = str(excinfo.value)
    assert excinfo.value.path == target
    assert field in text and '应为' in text
    assert str(huge) not in text and str(-huge) not in text


def test_config_repr_and_str_redact_sensitive_values_recursively():
    values = {
        'datakey': 'sentinel-key-001',
        'nested': {'token': 'sentinel-token-002', 'visible': 'ok'},
        'items': [{'userid': 'sentinel-user-003', 'access_token': 'sentinel-access-004'}],
    }
    cfg = config.Config(values)
    rendered = repr(cfg) + str(cfg)
    for sentinel in (
        'sentinel-key-001', 'sentinel-token-002',
        'sentinel-user-003', 'sentinel-access-004',
    ):
        assert sentinel not in rendered
    assert '****' in rendered
    assert cfg['datakey'] == 'sentinel-key-001'
    assert cfg['nested']['token'] == 'sentinel-token-002'
    assert cfg['items'][0]['access_token'] == 'sentinel-access-004'


def test_legacy_load_stays_lenient_while_strict_entry_rejects(tmp_path, monkeypatch):
    resource = _resource_root(tmp_path)
    monkeypatch.setattr(config, 'EXAMPLE_PATH', resource / 'config' / 'sportrun.example.json')
    bad = tmp_path / 'bad.json'
    bad.write_text('{"sentinel":', encoding='utf-8')
    cfg = config.load(bad)
    assert cfg['api'] == 'https://example.invalid'
    assert cfg['example_only'] is True
    with pytest.raises(config.ConfigError):
        config.load_strict(bad)


def test_save_atomic_flushes_and_replaces_without_leaving_temp_files(tmp_path, monkeypatch):
    target = tmp_path / 'cfg.json'
    real_fsync = os.fsync
    calls = []

    def recording_fsync(fd):
        calls.append(fd)
        return real_fsync(fd)

    monkeypatch.setattr(config.os, 'fsync', recording_fsync)
    result = config.save_atomic({'a': 1, 'datakey': 'sentinel-key'}, target)

    assert result == target
    assert calls
    assert json.loads(target.read_text(encoding='utf-8'))['a'] == 1
    assert not list(tmp_path.glob('.tmp-*.json'))
    if os.name != 'nt':
        assert stat.S_IMODE(target.stat().st_mode) & 0o077 == 0


def test_save_atomic_failure_preserves_old_file_and_cleans_temp(tmp_path, monkeypatch):
    target = tmp_path / 'cfg.json'
    target.write_text('{"old": true}\n', encoding='utf-8')
    original = target.read_bytes()

    def fail_replace(src, dst):
        raise OSError('synthetic replace failure')

    monkeypatch.setattr(config.os, 'replace', fail_replace)
    with pytest.raises(config.ConfigError) as excinfo:
        config.save_atomic({'new': 'sentinel-new-value'}, target)
    assert target.read_bytes() == original
    assert not list(tmp_path.glob('.tmp-*.json'))
    assert 'sentinel-new-value' not in str(excinfo.value)


def test_save_atomic_fsync_failure_preserves_old_file_and_cleans_temp(tmp_path, monkeypatch):
    target = tmp_path / 'cfg.json'
    target.write_text('{"old": true}\n', encoding='utf-8')
    original = target.read_bytes()

    def fail_fsync(fd):
        raise OSError('synthetic fsync failure')

    monkeypatch.setattr(config.os, 'fsync', fail_fsync)
    with pytest.raises(config.ConfigError):
        config.save_atomic({'new': 'sentinel-new-value'}, target)
    assert target.read_bytes() == original
    assert not list(tmp_path.glob('.tmp-*.json'))


def test_save_atomic_rejects_non_mapping_and_unserializable_values(tmp_path):
    target = tmp_path / 'cfg.json'
    target.write_text('{"old": true}\n', encoding='utf-8')
    original = target.read_bytes()

    with pytest.raises(config.ConfigError):
        config.save_atomic([], target)
    with pytest.raises(config.ConfigError):
        config.save_atomic({'bad': {1, 2}}, target)
    assert target.read_bytes() == original
    assert not list(tmp_path.glob('.tmp-*.json'))


def test_fsync_directory_swallows_close_failure(tmp_path, monkeypatch):
    calls = []

    def fake_open(path, flags):
        calls.append(('open', path, flags))
        return 91

    def fake_fsync(fd):
        calls.append(('fsync', fd))

    def fake_close(fd):
        calls.append(('close', fd))
        raise OSError('synthetic directory close failure')

    monkeypatch.setattr(config, 'os', SimpleNamespace(
        name='posix', O_RDONLY=0, O_DIRECTORY=65536,
        open=fake_open, fsync=fake_fsync, close=fake_close,
    ))

    config._fsync_directory(tmp_path)

    assert calls == [
        ('open', str(tmp_path), 65536), ('fsync', 91), ('close', 91),
    ]


def test_fsync_directory_is_best_effort_for_open_fsync_and_non_posix(tmp_path, monkeypatch):
    def must_not_run(*args):
        raise AssertionError('must not be called')

    monkeypatch.setattr(config, 'os', SimpleNamespace(
        name='nt', O_RDONLY=0, O_DIRECTORY=0,
        open=must_not_run, fsync=must_not_run, close=must_not_run,
    ))
    config._fsync_directory(tmp_path)

    opened = []

    def failing_open(path, flags):
        opened.append(path)
        raise OSError('synthetic directory open failure')

    monkeypatch.setattr(config, 'os', SimpleNamespace(
        name='posix', O_RDONLY=0, O_DIRECTORY=0,
        open=failing_open, fsync=must_not_run, close=must_not_run,
    ))
    config._fsync_directory(tmp_path)
    assert opened == [str(tmp_path)]

    calls = []

    def failing_fsync(fd):
        calls.append(('fsync', fd))
        raise OSError('synthetic directory fsync failure')

    def closing(fd):
        calls.append(('close', fd))

    monkeypatch.setattr(config, 'os', SimpleNamespace(
        name='posix', O_RDONLY=0, O_DIRECTORY=0,
        open=lambda path, flags: 17, fsync=failing_fsync, close=closing,
    ))
    config._fsync_directory(tmp_path)
    assert calls == [('fsync', 17), ('close', 17)]


def test_save_atomic_survives_directory_close_failure(tmp_path, monkeypatch):
    target = tmp_path / 'cfg.json'
    real_os = config.os
    dir_fd = 424242
    state = {'closed': [], 'synced': []}

    class _FakeOs:
        name = 'posix'
        O_RDONLY = real_os.O_RDONLY
        O_DIRECTORY = getattr(real_os, 'O_DIRECTORY', 0)

        def __getattr__(self, name):
            return getattr(real_os, name)

        def open(self, path, flags):
            assert Path(path) == tmp_path
            return dir_fd

        def fsync(self, fd):
            if fd == dir_fd:
                state['synced'].append(fd)
                return None
            return real_os.fsync(fd)

        def close(self, fd):
            state['closed'].append(fd)
            if fd == dir_fd:
                raise OSError('synthetic directory close failure')
            return real_os.close(fd)

    monkeypatch.setattr(config, 'os', _FakeOs())

    result = config.save_atomic(
        {'km': 1.5, 'datakey': 'sentinel-key-legacy'}, target,
    )

    assert result == target
    assert json.loads(target.read_text(encoding='utf-8')) == {
        'km': 1.5, 'datakey': 'sentinel-key-legacy',
    }
    assert state['synced'] == [dir_fd]
    assert state['closed'] == [dir_fd]
    assert not list(tmp_path.glob('.tmp-*.json'))


@pytest.mark.parametrize('literal', ['NaN', 'Infinity', '-Infinity'])
def test_strict_reads_reject_nonstandard_json_constants(tmp_path, monkeypatch, literal):
    resource = _resource_root(tmp_path)
    state = tmp_path / 'state'
    layout = paths.RuntimePaths.from_roots(resource, state_root=state)
    target = layout.config_file
    target.parent.mkdir(parents=True)
    sentinel_key = 'sentinel-unknown-field-77'
    target.write_text(
        '{"%s": %s, "km": 2.5}' % (sentinel_key, literal), encoding='utf-8',
    )
    monkeypatch.setattr(config, 'EXAMPLE_PATH', layout.example_config_file)

    for reader, kwargs in (
        (config.read_json_file, {'path': target}),
        (config.load_settings, {'runtime_paths': layout}),
        (config.load_strict, {'path': target}),
    ):
        with pytest.raises(config.ConfigError) as excinfo:
            reader(**kwargs)
        assert excinfo.value.path == target
        assert sentinel_key not in str(excinfo.value)
        assert '非标准数值常量' in str(excinfo.value)


def test_nonstandard_constant_in_example_is_reported_against_example(tmp_path):
    resource = _resource_root(tmp_path)
    example = resource / 'config' / 'sportrun.example.json'
    example.write_text('{"api": "https://example.invalid", "unknown": NaN}', encoding='utf-8')
    layout = paths.RuntimePaths.from_roots(resource, state_root=tmp_path / 'state')
    assert not layout.config_file.exists()

    with pytest.raises(config.ConfigError) as excinfo:
        config.load_settings(runtime_paths=layout)

    assert excinfo.value.path == layout.example_config_file
    assert layout.example_config_file == example


def test_standard_numeric_values_roundtrip_through_strict_read_and_save(tmp_path):
    resource = _resource_root(tmp_path)
    layout = paths.RuntimePaths.from_roots(resource, state_root=tmp_path / 'state')
    target = layout.config_file
    target.parent.mkdir(parents=True)
    data = {
        'km': 2.25,
        'count': 12,
        'negative': -0.5,
        'large': 1e300,
        'unknown': {'values': [0, 1, -2.5, 3.125]},
    }
    target.write_text(json.dumps(data), encoding='utf-8')

    assert config.read_json_file(target) == data
    cfg = config.load_settings(runtime_paths=layout)
    for key, value in data.items():
        assert cfg[key] == value

    config.save_atomic(cfg, runtime_paths=layout)
    saved_text = target.read_text(encoding='utf-8')
    assert 'NaN' not in saved_text
    assert 'Infinity' not in saved_text
    assert json.loads(saved_text) == dict(cfg)
    assert config.load_settings(runtime_paths=layout) == cfg


def test_legacy_load_still_accepts_nonstandard_constants(tmp_path, monkeypatch):
    resource = _resource_root(tmp_path)
    monkeypatch.setattr(config, 'EXAMPLE_PATH', resource / 'config' / 'sportrun.example.json')
    legacy = tmp_path / 'legacy.json'
    legacy.write_text('{"km": 1.5, "legacy_nan": NaN}', encoding='utf-8')

    cfg = config.load(legacy)

    assert math.isnan(cfg['legacy_nan'])
    assert cfg['km'] == 1.5
    assert cfg['example_only'] is True
    with pytest.raises(config.ConfigError):
        config.load_strict(legacy)


def test_missing_target_reports_example_path_when_example_validation_fails(tmp_path):
    sentinel = 'sentinel-example-km-881'
    resource = _resource_root(tmp_path, example={
        'api': 'https://example.invalid',
        'km': sentinel,
    })
    layout = paths.RuntimePaths.from_roots(resource, state_root=tmp_path / 'state')
    assert not layout.config_file.exists()

    with pytest.raises(config.ConfigError) as excinfo:
        config.load_settings(runtime_paths=layout)

    assert excinfo.value.path == layout.example_config_file
    assert 'km' in str(excinfo.value)
    assert sentinel not in str(excinfo.value)


def test_explicit_path_takes_priority_over_runtime_paths_for_load_and_save(tmp_path):
    resource = _resource_root(tmp_path, example={
        'api': 'https://layout.invalid',
        'km': 1.0,
    })
    layout = paths.RuntimePaths.from_roots(resource, state_root=tmp_path / 'state')
    layout.config_file.parent.mkdir(parents=True)
    layout.config_file.write_text(
        json.dumps({'km': 11.0, 'origin': 'layout'}), encoding='utf-8',
    )
    layout_before = layout.config_file.read_bytes()
    explicit = tmp_path / 'explicit.json'
    explicit.write_text(
        json.dumps({'km': 22.0, 'origin': 'explicit'}), encoding='utf-8',
    )

    cfg = config.load_settings(explicit, runtime_paths=layout)
    assert cfg['api'] == 'https://layout.invalid'
    assert cfg['km'] == 22.0
    assert cfg['origin'] == 'explicit'

    config.save_atomic(
        {'km': 33.0, 'origin': 'saved-explicit'}, explicit, runtime_paths=layout,
    )
    assert json.loads(explicit.read_text(encoding='utf-8')) == {
        'km': 33.0, 'origin': 'saved-explicit',
    }
    assert layout.config_file.read_bytes() == layout_before


def test_runtime_paths_ignore_current_environment_and_read_write_same_layout(
    tmp_path, monkeypatch,
):
    resource = _resource_root(tmp_path, example={
        'api': 'https://layout.invalid',
        'km': 1.0,
    })
    layout = paths.RuntimePaths.from_roots(resource, state_root=tmp_path / 'state')
    layout.config_file.parent.mkdir(parents=True)
    layout.config_file.write_text(
        json.dumps({'km': 4.5, 'origin': 'layout'}), encoding='utf-8',
    )

    env_resource = _resource_root(tmp_path / 'env', example={
        'api': 'https://env.invalid',
        'km': 9.0,
    })
    env_layout = paths.RuntimePaths.from_roots(
        env_resource, state_root=tmp_path / 'env-state',
    )
    env_layout.config_file.parent.mkdir(parents=True)
    env_layout.config_file.write_text(
        json.dumps({'km': 8.5, 'origin': 'environment'}), encoding='utf-8',
    )
    env_before = env_layout.config_file.read_bytes()
    monkeypatch.setenv('SPORTRUN_ROOT', str(env_resource))
    monkeypatch.setenv('SPORTRUN_HOME', str(env_layout.state_root))
    monkeypatch.delenv('SPORTRUN_DB_DIR', raising=False)

    cfg = config.load_settings(runtime_paths=layout)
    assert cfg['api'] == 'https://layout.invalid'
    assert cfg['km'] == 4.5
    assert cfg['origin'] == 'layout'

    config.save_atomic(
        {'km': 5.5, 'origin': 'saved'}, runtime_paths=layout,
    )
    assert json.loads(layout.config_file.read_text(encoding='utf-8')) == {
        'km': 5.5, 'origin': 'saved',
    }
    assert config.load_settings(runtime_paths=layout)['origin'] == 'saved'
    assert env_layout.config_file.read_bytes() == env_before
    assert not (resource / 'config' / 'sportrun.json').exists()
    assert not (env_resource / 'config' / 'sportrun.json').exists()


def test_legacy_default_entries_keep_import_time_snapshot(tmp_path, monkeypatch):
    snapshot = tmp_path / 'snapshot'
    snapshot.mkdir()
    example = snapshot / 'sportrun.example.json'
    target = snapshot / 'sportrun.json'
    example.write_text(
        json.dumps({'api': 'https://snapshot.invalid', 'km': 1.0, 'origin': 'example'}),
        encoding='utf-8',
    )
    target.write_text(
        json.dumps({'km': 2.0, 'origin': 'target'}), encoding='utf-8',
    )
    monkeypatch.setattr(config, 'EXAMPLE_PATH', example)
    monkeypatch.setattr(config, 'CONFIG_PATH', target)

    env_resource = _resource_root(tmp_path / 'env', example={
        'api': 'https://env.invalid',
        'km': 9.0,
    })
    env_layout = paths.RuntimePaths.from_roots(
        env_resource, state_root=tmp_path / 'env-state',
    )
    env_layout.config_file.parent.mkdir(parents=True)
    env_layout.config_file.write_text(
        json.dumps({'km': 8.5, 'origin': 'environment'}), encoding='utf-8',
    )
    env_before = env_layout.config_file.read_bytes()
    monkeypatch.setenv('SPORTRUN_ROOT', str(env_resource))
    monkeypatch.setenv('SPORTRUN_HOME', str(env_layout.state_root))

    for loader in (config.load, config.load_strict):
        cfg = loader()
        assert cfg['api'] == 'https://snapshot.invalid'
        assert cfg['km'] == 2.0
        assert cfg['origin'] == 'target'

    assert config.save({'km': 3.0, 'origin': 'saved'}) == target
    assert json.loads(target.read_text(encoding='utf-8')) == {
        'km': 3.0, 'origin': 'saved',
    }
    assert env_layout.config_file.read_bytes() == env_before
    assert not (env_resource / 'config' / 'sportrun.json').exists()
