import json
import time

import pytest

from sportrun import accounts, cli, config, credentials, db, device, device_catalog, device_cli, device_profiles, proxy_bridge


def _setup_account(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'BACKUP_DIR', tmp_path / 'db-backups')
    db.ensure_master()
    openid = 'oriFLOW00000000000000000001'
    db.register_account({'openid': openid, 'userid': 'U1', 'alias': 'acct', 'schoolId': 'SH001005'})
    db.set_active(openid)
    cfg_path = tmp_path / 'config' / 'sportrun.json'
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg = {'openid': openid, 'userid': 'U1', 'schoolId': 'SH001005'}  # 故意没有全局设备字段
    cfg_path.write_text(json.dumps(cfg), encoding='utf-8')
    monkeypatch.setattr(config, 'CONFIG_PATH', cfg_path)
    return openid, cfg_path, cfg


def _catalog_candidate(entry, platform):
    return device_catalog.load_catalog().candidates_for_entry(entry, platform)[0]


def test_device_profile_priority_activation_and_setup_gate(tmp_path, monkeypatch):
    openid, _cfg_path, _cfg = _setup_account(tmp_path, monkeypatch)
    legacy_ua = 'Mozilla/5.0 (Linux; Android 13; LEGACY) MiniProgramEnv/android'
    legacy = device.build_profile('Xiaomi', 'LEGACY', legacy_ua)
    db.set_account(openid, {'extra': {'device': legacy.as_dict()}})
    assert device.resolve_profile({'brand': 'X', 'model': 'Y', 'ua': legacy_ua}, db.get_account(openid)).model == 'LEGACY'

    device_profiles.mark_setup_required(openid, True, 'wmpf-account-ingest')
    with pytest.raises(device.DeviceSetupRequiredError):
        device.resolve_profile({'brand': 'X', 'model': 'Y', 'ua': legacy_ua}, db.get_account(openid))

    catalog = device_catalog.load_catalog()
    row_a = next(e for e in catalog.entries if e.brand == 'Xiaomi' and e.native_model == '25113PN0EC')
    row_b = next(e for e in catalog.entries if e.brand == 'Xiaomi' and e.native_model == '25113PN0EG')
    rec_a = device_profiles.save_verified_profile(openid, _catalog_candidate(row_a, 'android'))
    device_profiles.save_verified_profile(openid, _catalog_candidate(row_b, 'android'))
    assert device.resolve_profile({'brand': 'X', 'model': 'Y', 'ua': legacy_ua}, db.get_account(openid)).model == '25113PN0EG'
    device_profiles.activate_profile(openid, rec_a['profile_id'])
    assert device.resolve_profile({'brand': 'X', 'model': 'Y', 'ua': legacy_ua}, db.get_account(openid)).model == '25113PN0EC'
    assert device_profiles.count_verified(openid) == 2


def _inputs_for_index(index_zero: int, page_size: int = device_cli.PAGE_SIZE):
    return ['n'] * (index_zero // page_size) + [str(index_zero % page_size + 1)]


def test_interactive_tree_selects_iphone_air_without_free_text():
    catalog = device_catalog.load_catalog()
    inputs = []
    inputs += _inputs_for_index(0)  # iPhone / iPad
    inputs += _inputs_for_index(catalog.brands('ios').index('iPhone'))
    series = catalog.series('ios', 'iPhone')
    inputs += _inputs_for_index(series.index('iPhone'))
    models = catalog.models('ios', 'iPhone', 'iPhone')
    inputs += _inputs_for_index(models.index('iPhone Air'))
    variants = catalog.variants('ios', 'iPhone', 'iPhone Air', 'iPhone')
    inputs += _inputs_for_index([v.option_id for v in variants].index(next(v.option_id for v in variants if v.hardware_id == 'iPhone18,4')))
    it = iter(inputs)
    selected = device_cli.select_entry_interactive(input_fn=lambda _p: next(it), output_fn=lambda _s: None)
    assert selected['status'] == 'selected'
    assert selected['platform'] == 'ios'
    assert selected['entry'].hardware_id == 'iPhone18,4'
    assert selected['entry'].marketing_name == 'iPhone Air'


def test_android_small_variant_set_offers_ordered_catalog_verification():
    catalog = device_catalog.load_catalog()
    sample = next(e for e in catalog.entries if e.brand == 'Xiaomi' and e.native_model == '25113PN0EC')
    variants = device_catalog.selection_options(
        'android', brand='Xiaomi', series=sample.series, marketing_name='Xiaomi 17'
    )
    assert 1 <= len(variants) <= 4
    inputs = []
    inputs += _inputs_for_index([o['id'] for o in device_catalog.platform_options()].index('android'))
    inputs += _inputs_for_index(catalog.brands('android').index('Xiaomi'))
    inputs += _inputs_for_index(catalog.series('android', 'Xiaomi').index(sample.series))
    inputs += _inputs_for_index(catalog.models('android', 'Xiaomi', sample.series).index('Xiaomi 17'))
    inputs += _inputs_for_index(len(variants))  # 最后一个选项是“系统按目录顺序只读验证”
    it = iter(inputs)
    selected = device_cli.select_entry_interactive(input_fn=lambda _p: next(it), output_fn=lambda _s: None)
    assert selected['status'] == 'selected'
    assert len(selected['entries']) == len(variants)
    models = {entry.native_model for entry in selected['entries']}
    assert {'25113PN0EC', '25113PN0EG', '25113PN0EI'} <= models


def test_device_cli_has_no_manual_brand_model_arguments(monkeypatch, capsys):
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda *_a, **_kw: {'state': 'provisional'})
    code = cli.main(['device', 'resolve', '--account', 'acct', '--brand', 'Xiaomi'])
    err = capsys.readouterr().err
    assert code == 2
    assert '未知参数' in err or 'unrecognized' in err


def test_noninteractive_resolve_returns_next_action(tmp_path, monkeypatch):
    openid, _cfg_path, _cfg = _setup_account(tmp_path, monkeypatch)
    device_profiles.mark_setup_required(openid, True, 'wmpf-account-ingest')
    result, code = device_cli.resolve_account_device('acct', interactive=False, is_tty=False)
    assert code == 2
    assert result['status'] == 'needs_device_resolution'
    assert result['next_action'] == 'sportrun device resolve --account acct'


def test_noninteractive_resolve_cli_emits_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda *_a, **_kw: {'state': 'provisional'})
    openid, _cfg_path, _cfg = _setup_account(tmp_path, monkeypatch)
    device_profiles.mark_setup_required(openid, True, 'wmpf-account-ingest')
    assert device_cli.main(['resolve', '--account', 'acct', '--non-interactive']) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload['status'] == 'needs_device_resolution'
    assert payload['next_action'] == 'sportrun device resolve --account acct'


def test_resolve_account_device_interactive_verifies_and_persists(tmp_path, monkeypatch):
    openid, _cfg_path, _cfg = _setup_account(tmp_path, monkeypatch)
    device_profiles.mark_setup_required(openid, True, 'wmpf-account-ingest')
    catalog = device_catalog.load_catalog()
    entry = next(e for e in catalog.entries if e.native_model == '25113PN0EC')
    monkeypatch.setattr(device_cli, 'select_entry_interactive', lambda **kw: {
        'status': 'selected', 'entry': entry, 'platform': 'android'
    })
    monkeypatch.setattr(config, 'load_strict', lambda path=None: {
        'api': 'https://example.test', 'datakey': 'KEY', 'openid': openid, 'userid': 'U1'
    })
    def transport(cfg, data, candidate):
        assert data['brand'] == 'Xiaomi' and data['model'] == '25113PN0EC'
        return {'ok': True, 'http_status': 200, 'parse_ok': True, 'body': {'retcode': '000000', 'retmsg': '执行成功！'}}
    result, code = device_cli.resolve_account_device(
        'acct', interactive=True, is_tty=True, transport=transport,
        input_fn=input, output_fn=lambda _s: None)
    assert code == 0 and result['status'] == 'verified'
    state = device_profiles.get_state(openid)
    assert state['device_setup_required'] is False
    assert device_profiles.count_verified(openid) == 1
    assert state['profiles'][0]['model'] == '25113PN0EC'
    resolved = device.resolve_profile(
        {'brand': 'X', 'model': 'Y', 'ua': state['profiles'][0]['ua']}, db.get_account(openid)
    )
    assert resolved.model == '25113PN0EC'
    assert resolved.catalog_entry_id == entry.option_id
    assert resolved.verification_retcode == '000000'
    assert resolved.verified_at


def test_existing_profile_can_be_reused_or_grant_readonly_verification_of_another_device(
    tmp_path, monkeypatch
):
    openid, _cfg_path, _cfg = _setup_account(tmp_path, monkeypatch)
    catalog = device_catalog.load_catalog()
    first = next(e for e in catalog.entries if e.native_model == '25113PN0EC')
    second = next(e for e in catalog.entries if e.native_model == '25113PN0EG')
    device_profiles.save_verified_profile(openid, _catalog_candidate(first, 'android'))

    reused, reuse_code = device_cli.resolve_account_device(
        'acct', interactive=True, is_tty=True,
        input_fn=lambda _prompt: '1', output_fn=lambda _text: None,
    )
    assert reuse_code == 0
    assert reused['status'] == 'verified'
    assert device_profiles.count_verified(openid) == 1

    monkeypatch.setattr(device_cli, 'select_entry_interactive', lambda **kw: {
        'status': 'selected', 'entry': second, 'entries': [second], 'platform': 'android',
    })
    monkeypatch.setattr(config, 'load_strict', lambda path=None: {
        'api': 'https://example.test', 'datakey': 'KEY', 'openid': openid, 'userid': 'U1'
    })
    result, code = device_cli.resolve_account_device(
        'acct', interactive=True, is_tty=True,
        input_fn=lambda _prompt: '2', output_fn=lambda _text: None,
        transport=lambda cfg, data, candidate: {
            'ok': True, 'http_status': 200, 'parse_ok': True,
            'body': {'retcode': '000000', 'retmsg': '执行成功！'},
        },
    )
    assert code == 0 and result['status'] == 'verified'
    assert result['profile']['model'] == '25113PN0EG'
    assert device_profiles.count_verified(openid) == 2


def test_reusing_existing_profile_does_not_promote_unverified_network_binding(tmp_path, monkeypatch):
    openid, _cfg_path, _cfg = _setup_account(tmp_path, monkeypatch)
    catalog = device_catalog.load_catalog()
    entry = next(e for e in catalog.entries if e.native_model == '25113PN0EC')
    device_profiles.save_verified_profile(openid, _catalog_candidate(entry, 'android'))
    now = time.time()
    monkeypatch.setattr(proxy_bridge, 'BINDING_PATH', tmp_path / 'proxy_binding.json')
    monkeypatch.setattr(proxy_bridge, '_now', lambda: now)
    proxy_bridge._write_record({
        'version': 1, 'state': 'provisional', 'port': 7897,
        'verified_at': now, 'expires_at': now + proxy_bridge.LEASE_SECONDS,
        'direct_egress_hash': 'aaaaaaaaaaaaaaaa',
        'proxy_egress_hash': 'bbbbbbbbbbbbbbbb',
        'service_retcode': '000017',
    })

    result, code = device_cli.resolve_account_device(
        'acct', interactive=True, is_tty=True,
        input_fn=lambda _prompt: '1', output_fn=lambda _text: None,
    )

    assert code == 0 and result['tested_candidates'] == []
    assert proxy_bridge.summary()['status'] == 'provisional'


def test_wmpf_sync_marks_only_new_account_setup_required(tmp_path, monkeypatch):
    openid, cfg_path, _cfg = _setup_account(tmp_path, monkeypatch)
    accounts_path = tmp_path / 'config' / 'accounts.json'
    monkeypatch.setattr(credentials, 'CFG_PATH', cfg_path)
    monkeypatch.setattr(credentials, 'ACCOUNTS_PATH', accounts_path)
    # 已存在的 legacy 账号：只同步凭据，不强制新账号解析。
    monkeypatch.setattr(credentials, 'detect_current_credential', lambda timeout=60: {
        'ok': True, 'openid': openid, 'userid': 'U1', 'schoolId': 'SH001005', 'studentNo': 'S1'
    })
    existing = credentials.sync_credential(record=True, alias='acct')
    assert existing['ok'] is True
    assert device_profiles.get_state(openid)['device_setup_required'] is False

    new_openid = 'oriFLOWNEW000000000000000002'
    cfg_path.write_text(json.dumps({'openid': '', 'userid': ''}), encoding='utf-8')
    monkeypatch.setattr(credentials, 'detect_current_credential', lambda timeout=60: {
        'ok': True, 'openid': new_openid, 'userid': 'U2', 'schoolId': 'SH001005', 'studentNo': 'S2'
    })
    result = credentials.sync_credential(record=True, alias='newacct')
    assert result['ok'] is True
    assert result['device_setup_required'] is True
    state = device_profiles.get_state(new_openid)
    assert state['device_setup_required'] is True
    assert state['device_setup_reason'] == 'wmpf-account-ingest'


def test_other_new_account_registration_paths_enter_the_same_setup_gate(tmp_path, monkeypatch):
    _setup_account(tmp_path, monkeypatch)
    openid = 'oriMANUALNEW000000000000000001'
    info = accounts._db_account(openid, 'U3', 'SH001005', 'manual-new')
    assert info['created'] is True
    assert info['device_setup_required'] is True
    assert device_profiles.get_state(openid)['device_setup_required'] is True


def test_business_command_guard_blocks_until_device_resolved(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda *_a, **_kw: {'state': 'active'})
    openid, cfg_path, cfg = _setup_account(tmp_path, monkeypatch)
    device_profiles.mark_setup_required(openid, True, 'wmpf-account-ingest')
    monkeypatch.setattr(config, 'CONFIG_PATH', cfg_path)
    code = cli.main(['run', 'check'])
    err = capsys.readouterr().err
    assert code == 2
    assert '尚未完成设备选项解析' in err
    assert 'sportrun device resolve --account acct' in err


def test_business_guard_fails_closed_when_account_device_state_is_corrupt(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda *_a, **_kw: {'state': 'active'})
    openid, cfg_path, _cfg = _setup_account(tmp_path, monkeypatch)
    db.set_account(openid, {'extra': '{not-json'})
    monkeypatch.setattr(config, 'CONFIG_PATH', cfg_path)
    code = cli.main(['run', 'check'])
    err = capsys.readouterr().err
    assert code == 2
    assert '无法确认账号设备状态' in err


def test_device_cli_list_and_use_activate_profiles(tmp_path, monkeypatch, capsys):
    openid, _cfg_path, _cfg = _setup_account(tmp_path, monkeypatch)
    catalog = device_catalog.load_catalog()
    entries = [next(e for e in catalog.entries if e.native_model == m) for m in ('25113PN0EC', '25113PN0EG')]
    records = [device_profiles.save_verified_profile(openid, _catalog_candidate(e, 'android')) for e in entries]
    assert device_cli.main(['list', '--account', 'acct']) == 0
    listing = json.loads(capsys.readouterr().out)
    assert len(listing['profiles']) == 2
    assert device_cli.main(['use', '--account', 'acct', records[0]['profile_id']]) == 0
    used = json.loads(capsys.readouterr().out)
    assert used['status'] == 'activated'
    assert device_profiles.get_state(openid)['active_device_profile_id'] == records[0]['profile_id']
