import json

import pytest

from sportrun import api, config, db, device, opsec, repair, runner, server_errors


@pytest.fixture
def env(tmp_path, monkeypatch):
    dbdir = tmp_path / 'db'
    cfgdir = tmp_path / 'config'
    (tmp_path / 'work').mkdir()
    cfgdir.mkdir()
    monkeypatch.setattr(db, 'DB_DIR', dbdir)
    monkeypatch.setattr(db, 'MASTER_PATH', dbdir / 'master.sqlite3')
    monkeypatch.setattr(db, 'BACKUP_DIR', tmp_path / 'db-backups')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    monkeypatch.setattr(runner, '_CFG_PATH', cfgdir / 'sportrun.json')
    monkeypatch.setattr(api, 'CONFIG_PATH', cfgdir / 'sportrun.json')
    monkeypatch.setattr(repair, 'CFG_PATH', cfgdir / 'sportrun.json')
    monkeypatch.setattr(opsec, 'CONFIG', cfgdir / 'sportrun.json')
    monkeypatch.setattr(config, 'CONFIG_PATH', cfgdir / 'sportrun.json')
    monkeypatch.setattr(runner, 'WORK', tmp_path / 'work')
    monkeypatch.setattr(runner, 'LOG', tmp_path / 'work' / 'auto.log')
    monkeypatch.setattr(runner, 'STATE', tmp_path / 'work' / 'state.json')
    db.ensure_master()
    openid = 'oriDEVICE000000000000000001'
    db.register_account({'openid': openid, 'userid': 'U1', 'schoolId': 'SH001005'})
    db.set_active(openid)
    cfg = {
        'openid': openid, 'userid': 'U1', 'schoolId': 'SH001005',
        'brand': 'HUAWEI', 'model': 'NOH-AN00',
        'ua': 'Mozilla/5.0 (Linux; Android 12; NOH-AN00) MicroMessenger MiniProgramEnv/android',
        'datakey': 'K', 'api': 'https://example.test', 'campus_default': 'shangchuan',
    }
    (cfgdir / 'sportrun.json').write_text(json.dumps(cfg), encoding='utf-8')
    return tmp_path, cfg, openid


def test_runner_uses_configured_device_not_literal(env, monkeypatch):
    tmp, cfg, openid = env
    runner.reload_config(path=tmp / 'config/sportrun.json', require_identity=True)
    captured = {}
    monkeypatch.setattr(runner, 'post', lambda path, data, ua=True: captured.update(path=path, data=data) or {'retcode': '000000'})
    runner.get_home()
    assert captured['data']['brand'] == 'HUAWEI'
    assert captured['data']['model'] == 'NOH-AN00'
    runner.start_run('shangchuan', {'lineId': 1}, 1.0, 2.0)
    assert captured['data']['brand'] == 'HUAWEI'
    assert captured['data']['model'] == 'NOH-AN00'
    runner.stop_run('detail', 1, 1.52, [], 1, stop_code='CODE')
    assert captured['data']['brand'] == 'HUAWEI'
    assert captured['data']['model'] == 'NOH-AN00'


def test_api_uses_same_effective_device(env, monkeypatch):
    tmp, cfg, openid = env
    captured = {}
    monkeypatch.setattr(api.SportRunAPI, 'request', lambda self, path, data=None, **kw: captured.update(data=data) or {'retcode': '000000'})
    client = api.SportRunAPI()
    assert client.cfg['brand'] == 'HUAWEI'
    assert client.cfg['model'] == 'NOH-AN00'
    client.get_home()
    assert captured['data']['brand'] == 'HUAWEI'
    assert captured['data']['model'] == 'NOH-AN00'


def test_missing_device_config_is_explicit():
    with pytest.raises(device.DeviceConfigError):
        device.from_config({'brand': '', 'model': '', 'ua': ''})
    with pytest.raises(device.DeviceConfigError):
        device.from_config({'brand': 'Xiaomi', 'model': 'M2012K11AC', 'ua': 'no android'})


def test_invalid_reload_keeps_previous_snapshot(env, monkeypatch):
    tmp, cfg, openid = env
    runner.reload_config(path=tmp / 'config/sportrun.json', require_identity=True)
    old = (runner.BRAND, runner.MODEL, runner.UA, runner.OPENID)
    (tmp / 'config/sportrun.json').write_text('{bad json', encoding='utf-8')
    with pytest.raises(Exception):
        runner.reload_config(path=tmp / 'config/sportrun.json', require_identity=True)
    assert (runner.BRAND, runner.MODEL, runner.UA, runner.OPENID) == old


def test_account_extra_device_override(env):
    tmp, cfg, openid = env
    db.set_account(openid, {'extra': {'device': {
        'brand': 'Xiaomi', 'model': 'M2012K11AC',
        'ua': 'Mozilla/5.0 (Linux; Android 13; M2012K11AC) MiniProgramEnv/android'}}})
    runner.reload_config(path=tmp / 'config/sportrun.json', require_identity=True)
    assert runner.BRAND == 'Xiaomi'
    assert runner.MODEL == 'M2012K11AC'


def test_switch_replaces_school_and_keeps_device(env):
    tmp, cfg, openid = env
    b = 'oriDEVICE000000000000000002'
    db.register_account({'openid': b, 'userid': 'U2', 'schoolId': 'SH002'})
    db.switch_account(b, cfg_path=tmp / 'config/sportrun.json')
    data = json.loads((tmp / 'config/sportrun.json').read_text(encoding='utf-8'))
    assert data['openid'] == b
    assert data['schoolId'] == 'SH002'
    assert data['brand'] == 'HUAWEI' and data['model'] == 'NOH-AN00'


def test_switch_rolls_back_on_set_active_failure(env, monkeypatch):
    tmp, cfg, openid = env
    b = 'oriDEVICE000000000000000003'
    db.register_account({'openid': b, 'userid': 'U3', 'schoolId': 'SH002'})
    before = json.loads((tmp / 'config/sportrun.json').read_text(encoding='utf-8'))
    monkeypatch.setattr(db, 'set_active', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('db busy')))
    with pytest.raises(RuntimeError):
        db.switch_account(b, cfg_path=tmp / 'config/sportrun.json')
    after = json.loads((tmp / 'config/sportrun.json').read_text(encoding='utf-8'))
    assert after == before


def test_classifier_000017_exact():
    err = server_errors.classify_server_error(
        {'retcode': '000017', 'retmsg': '当前设备型号为非用户常用设备'})
    assert err is not None
    assert err.code == '000017'
    assert err.category == 'device_binding_rejected'
    assert err.raw_response['retmsg'] == '当前设备型号为非用户常用设备'
    assert server_errors.classify_server_error({'retcode': '999999'}).code == '999999'
    assert server_errors.classify_server_error({'retcode': 'NET_ERR'}).kind == 'transport'
    assert server_errors.classify_server_error({'error': 'boom'}) is None


def test_do_run_get_home_000017_aborts_and_records(env, monkeypatch):
    tmp, cfg, openid = env
    called = []
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': '000017', 'retmsg': '非常用设备'})
    monkeypatch.setattr(runner, 'get_run_line', lambda *a, **k: called.append('line') or {'retcode': '000000'})
    monkeypatch.setattr(runner, 'start_run', lambda *a, **k: called.append('start') or {'retcode': '000000'})
    assert runner.do_run('shangchuan', 360, 1.52) is False
    assert called == []
    assert runner.LAST_RUN_RESULT['status'] == 'device_binding_rejected'
    assert runner.LAST_RUN_RESULT['get_home_retcode'] == '000017'
    feedback = db.list_server_feedback(openid)
    assert feedback and feedback[0]['retcode'] == '000017'
    # 历史失败不改变枚举资格
    assert openid in {r['openid'] for r in db.enumerate_accounts()}


def test_repair_device_never_forces_xiaomi(env, monkeypatch):
    tmp, cfg, openid = env
    # 完整且与预设匹配的档案：只允许修 UA，不改变 brand/model
    runner.reload_config(path=tmp / 'config/sportrun.json')
    cfg_path = tmp / 'config/sportrun.json'
    item = repair.repair_device()
    assert item['status'] == 'ok'
    data = json.loads(cfg_path.read_text(encoding='utf-8'))
    assert data['brand'] == 'HUAWEI' and data['model'] == 'NOH-AN00'


def test_repair_device_does_not_invent_missing_brand_model(env):
    tmp, cfg, openid = env
    cfg_path = tmp / 'config/sportrun.json'
    cfg_path.write_text(json.dumps({'openid': openid, 'userid': 'U1'}), encoding='utf-8')
    before = cfg_path.read_text(encoding='utf-8')
    item = repair.repair_device()
    assert item['status'] == 'warn'
    assert cfg_path.read_text(encoding='utf-8') == before


def test_do_run_invalid_config_blocks_network(env, monkeypatch):
    tmp, cfg, openid = env
    (tmp / 'config/sportrun.json').write_text('{bad', encoding='utf-8')
    called = []
    monkeypatch.setattr(runner, 'get_home', lambda: called.append('home') or {'retcode': '000000'})
    assert runner.do_run('shangchuan', 360, 1.52) is False
    assert called == []
    assert runner.LAST_RUN_RESULT['status'] == 'config_invalid'


def test_switch_empty_school_does_not_keep_previous(env):
    tmp, cfg, openid = env
    b = 'oriDEVICE000000000000000004'
    db.register_account({'openid': b, 'userid': 'U4'})  # school_id 为空
    db.switch_account(b, cfg_path=tmp / 'config/sportrun.json')
    data = json.loads((tmp / 'config/sportrun.json').read_text(encoding='utf-8'))
    assert data['openid'] == b
    assert data['schoolId'] == ''
    assert data['brand'] == 'HUAWEI'


def test_account_set_device_profile_is_used_by_runner(env, monkeypatch):
    tmp, cfg, openid = env
    import argparse
    from sportrun import accounts
    monkeypatch.setattr(accounts, 'CONFIG', tmp / 'config/sportrun.json')
    monkeypatch.setattr(accounts, 'ACCOUNTS', tmp / 'config/accounts.json')
    rc = accounts.cmd_set(argparse.Namespace(
        openid=openid, userid='U1', name='dev', school='SH001005', note='',
        device_profile='xiaomi-m2012k11ac', device_brand='', device_model='', device_ua=''))
    assert rc == 0
    runner.reload_config(path=tmp / 'config/sportrun.json', require_identity=True)
    assert (runner.BRAND, runner.MODEL) == ('Xiaomi', 'M2012K11AC')


def test_feedback_raw_preserves_classification(env, monkeypatch):
    tmp, cfg, openid = env
    before = (tmp / 'config/sportrun.json').read_bytes()
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': '000017', 'retmsg': '非常用设备'})
    assert runner.do_run('shangchuan', 360, 1.52) is False
    assert (tmp / 'config/sportrun.json').read_bytes() == before
    row = db.list_server_feedback(openid)[0]
    raw = json.loads(row['raw'])
    assert raw['classification']['category'] == 'device_binding_rejected'
    assert raw['profile_unchanged'] is True
    assert raw['request_device']['model'] == 'NOH-AN00'


def test_multirun_maps_device_rejection(env, monkeypatch):
    tmp, cfg, openid = env
    from sportrun import multirun
    db.register_account({'openid': 'oriDEVICE000000000000000005', 'userid': 'U5',
                         'alias': 'a5', 'schoolId': 'SH001005'})
    globals_cfg = tmp / 'config/multi.json'
    globals_cfg.parent.mkdir(exist_ok=True)
    globals_cfg.write_text(json.dumps(cfg), encoding='utf-8')
    monkeypatch.setattr(multirun, 'CFG_PATH', globals_cfg)
    monkeypatch.setattr(multirun, '_batch_lock', lambda: object())
    monkeypatch.setattr(multirun, '_wait_switch', lambda row: 'ok')
    monkeypatch.setattr(multirun, '_set_account', lambda row: None)
    monkeypatch.setattr(multirun, '_restore', lambda snap: None)
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    def fake_run(*a, **k):
        multirun.R.LAST_RUN_RESULT = {'status': 'device_binding_rejected',
                                      'get_home_retcode': '000017',
                                      'retmsg': '当前设备型号为非用户常用设备'}
        return False
    monkeypatch.setattr(multirun.R, 'do_run', fake_run)
    assert multirun.main(['run', '--task', 'health', '--accounts', 'a5', '--yes']) == 1


def test_switch_runtime_reload_failure_rolls_back(env, monkeypatch):
    tmp, cfg, openid = env
    b = 'oriDEVICE000000000000000006'
    db.register_account({'openid': b, 'userid': 'U6', 'schoolId': 'SH002'})
    before = json.loads((tmp / 'config/sportrun.json').read_text(encoding='utf-8'))
    monkeypatch.setattr(runner, 'reload_config', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('reload failed')))
    with pytest.raises(RuntimeError):
        db.switch_account(b, cfg_path=tmp / 'config/sportrun.json')
    after = json.loads((tmp / 'config/sportrun.json').read_text(encoding='utf-8'))
    assert after == before
    assert db.get_account(openid)['active'] == 1


def test_archived_active_account_blocks_do_run(env, monkeypatch):
    tmp, cfg, openid = env
    db.archive_account(openid)
    called = []
    monkeypatch.setattr(runner, 'get_home', lambda: called.append('home') or {'retcode': '000000'})
    assert runner.do_run('shangchuan', 360, 1.52) is False
    assert called == []
    assert runner.LAST_RUN_RESULT['status'] == 'config_invalid'


def test_http_non_200_business_000017_preserved(env, monkeypatch):
    tmp, cfg, openid = env
    runner.reload_config(path=tmp / 'config/sportrun.json', require_identity=True)
    class Resp:
        status_code = 400
        text = '{"retcode":"000017","retmsg":"非常用设备"}'
        def json(self):
            return {'retcode': '000017', 'retmsg': '非常用设备'}
    monkeypatch.setattr(runner, '_request', lambda *a, **k: Resp())
    res = runner.post('/f/api/getHome', {'openid': openid})
    assert res['retcode'] == '000017'
    assert res['http'] == 400


def test_do_run_punch_000017_stops_no_false_success(env, monkeypatch):
    tmp, cfg, openid = env
    calls = {'punch': 0}
    done = []
    line = {'retcode': '000000', 'lineId': 1, 'latitude': '1.0', 'longitude': '2.0',
            'lineArray': [{'deviceId': '1', 'latitude': '1.0', 'longitude': '2.0'}]}
    started = {'retcode': '000000', 'detailId': 'D1', 'lineArray': line['lineArray'],
               'minTime': '3.00', 'maxTime': '8.00', 'mileageTarget': 1.5}
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_run_line', lambda *a, **k: line)
    monkeypatch.setattr(runner, 'start_run', lambda *a, **k: started)
    monkeypatch.setattr(runner, 'stop_prereqs_ok', lambda: True)
    monkeypatch.setattr(runner, 'in_health_window', lambda: True)
    monkeypatch.setattr(runner, 'plan_duration', lambda *a, **k: 0.1)
    monkeypatch.setattr(runner.time, 'sleep', lambda *a, **k: None)
    monkeypatch.setattr(runner, 'mark_done', lambda *a, **k: done.append(1))
    def punch(*a, **k):
        calls['punch'] += 1
        return {'retcode': '000017', 'retmsg': '非常用设备'}
    monkeypatch.setattr(runner, 'punch_card', punch)
    monkeypatch.setattr(runner, 'stop_run', lambda *a, **k: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': '000000'})
    assert runner.do_run('shangchuan', 360, 1.52) is False
    assert calls['punch'] == 1
    assert done == []
    assert runner.LAST_RUN_RESULT['status'] == 'device_binding_rejected'
    assert runner.LAST_RUN_RESULT['punch_retcode'] == '000017'
    assert db.list_server_feedback(openid)[0]['retcode'] == '000017'


def test_do_run_get_run_line_000017_preserves_status(env, monkeypatch):
    tmp, cfg, openid = env
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_run_line', lambda *a, **k: {'retcode': '000017', 'retmsg': '非常用设备'})
    assert runner.do_run('shangchuan', 360, 1.52) is False
    assert runner.LAST_RUN_RESULT['status'] == 'device_binding_rejected'
    assert runner.LAST_RUN_RESULT['gate_retcode'] == '000017'
    assert db.list_server_feedback(openid)[0]['retcode'] == '000017'


def test_switch_no_previous_active_rolls_back_to_none(env, monkeypatch):
    tmp, cfg, openid = env
    b = 'oriDEVICE000000000000000007'
    db.register_account({'openid': b, 'userid': 'U7', 'schoolId': 'SH002'})
    db.clear_active()
    monkeypatch.setattr(runner, 'reload_config', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('reload failed')))
    with pytest.raises(RuntimeError):
        db.switch_account(b, cfg_path=tmp / 'config/sportrun.json')
    assert all(row['active'] == 0 for row in db.list_accounts())


def test_invalid_device_reload_does_not_replace_snapshot(env):
    tmp, cfg, openid = env
    runner.reload_config(path=tmp / 'config/sportrun.json', require_identity=True)
    old = (runner.BRAND, runner.MODEL, runner.UA)
    bad = dict(cfg)
    bad['ua'] = 'Mozilla/5.0 ... MiniProgramEnv/Windows'
    (tmp / 'config/sportrun.json').write_text(json.dumps(bad), encoding='utf-8')
    with pytest.raises(device.DeviceConfigError):
        runner.reload_config(path=tmp / 'config/sportrun.json', require_identity=True)
    assert (runner.BRAND, runner.MODEL, runner.UA) == old


def test_repair_device_safe_ua_only_branch(env):
    tmp, cfg, openid = env
    cfg_path = tmp / 'config/sportrun.json'
    bad = dict(cfg)
    bad['ua'] = 'Mozilla/5.0 (Linux; Android 12; NOH-AN00) MiniProgramEnv/Windows'
    cfg_path.write_text(json.dumps(bad), encoding='utf-8')
    item = repair.repair_device()
    assert item['status'] == 'ok'
    data = json.loads(cfg_path.read_text(encoding='utf-8'))
    assert data['brand'] == 'HUAWEI' and data['model'] == 'NOH-AN00'
    assert 'MiniProgramEnv/android' in data['ua']
    assert 'MiniProgramEnv/Windows' not in data['ua']
    assert (cfg_path.with_name(cfg_path.name + '.bak-device')).exists()


def test_morning_get_run_line_000017_records_feedback(env, monkeypatch):
    tmp, cfg, openid = env
    from sportrun import morning
    monkeypatch.setattr(morning, 'get_line_info', lambda campus: {'retcode': '000017', 'retmsg': '非常用设备'})
    monkeypatch.setattr(morning, 'log_line', lambda *a, **k: None)
    monkeypatch.setattr(morning.A, 'get_time_status', lambda: {'retcode': '000000', 'swipeStatus': '1'})
    monkeypatch.setattr(morning.A, 'acquire_run_lock', lambda: object())
    monkeypatch.setattr(morning.A, 'release_run_lock', lambda lock: None)
    monkeypatch.setattr(morning.A, '_abort_active_run', lambda: None)
    status, detail = morning.attempt_run(360, 1.52, 'shangchuan')
    assert status == 3
    assert '000017' in detail
    assert db.list_server_feedback(openid)[0]['retcode'] == '000017'


def test_requests_require_identity_context(env, monkeypatch):
    tmp, cfg, openid = env
    noident = dict(cfg)
    noident.pop('openid', None); noident.pop('userid', None)
    (tmp / 'config/sportrun.json').write_text(json.dumps(noident), encoding='utf-8')
    runner.reload_config(path=tmp / 'config/sportrun.json', require_identity=False)
    called = []
    monkeypatch.setattr(runner, 'post', lambda *a, **k: called.append(1))
    with pytest.raises(runner.RuntimeContextError):
        runner.get_home()
    assert called == []


def test_repair_device_dry_run_does_not_write(env):
    tmp, cfg, openid = env
    cfg_path = tmp / 'config/sportrun.json'
    bad = dict(cfg)
    bad['ua'] = 'Mozilla/5.0 (Linux; Android 12; NOH-AN00) MiniProgramEnv/Windows'
    cfg_path.write_text(json.dumps(bad), encoding='utf-8')
    before = cfg_path.read_bytes()
    item = repair.repair_device(dry_run=True)
    assert item['status'] == 'warn'
    assert cfg_path.read_bytes() == before


def test_morning_invalid_context_no_requests(env, monkeypatch):
    tmp, cfg, openid = env
    from sportrun import morning
    (tmp / 'config/sportrun.json').write_text('{bad', encoding='utf-8')
    called = []
    monkeypatch.setattr(morning, 'get_line_info', lambda campus: called.append('line') or {})
    status, detail = morning.attempt_run(360, 1.52, 'shangchuan')
    assert status == 3 and 'config_invalid' in detail
    assert called == []


def test_morning_punch_000017_no_false_success(env, monkeypatch):
    tmp, cfg, openid = env
    from sportrun import morning
    called = {'punch': 0}
    done = []
    line = {'retcode': '000000', 'lineId': 1, 'latitude': '1.0', 'longitude': '2.0'}
    started = {'retcode': '000000', 'detailId': 'D1',
               'lineArray': [{'deviceId': '1', 'latitude': '1.0', 'longitude': '2.0'}],
               'minTime': '3.00', 'maxTime': '8.00', 'mileageTarget': 1.5}
    monkeypatch.setattr(morning, 'get_line_info', lambda campus: line)
    monkeypatch.setattr(morning, 'log_line', lambda *a, **k: None)
    monkeypatch.setattr(morning.A, 'get_time_status', lambda: {'retcode': '000000', 'swipeStatus': '1'})
    monkeypatch.setattr(morning.A, 'stop_prereqs_ok', lambda: True)
    monkeypatch.setattr(morning.A, 'start_run', lambda *a, **k: started)
    monkeypatch.setattr(morning.A, 'plan_duration', lambda *a, **k: 0.1)
    monkeypatch.setattr(morning.time, 'sleep', lambda *a, **k: None)
    monkeypatch.setattr(morning.A, 'build_meters_array',
                        lambda *a, **k: ([], 10.0, 1, 1.0))
    monkeypatch.setattr(morning.A, 'stop_run', lambda *a, **k: {'retcode': '000000'})
    monkeypatch.setattr(morning.A, 'mark_done', lambda *a, **k: done.append(1))
    def punch(*a, **k):
        called['punch'] += 1
        return {'retcode': '000017', 'retmsg': '非常用设备'}
    monkeypatch.setattr(morning.A, 'punch_card', punch)
    monkeypatch.setattr(morning.A, 'acquire_run_lock', lambda: object())
    monkeypatch.setattr(morning.A, 'release_run_lock', lambda lock: None)
    monkeypatch.setattr(morning.A, 'get_home', lambda: {'retcode': '000000'})
    monkeypatch.setattr(morning.A, '_abort_active_run', lambda: None)
    status, detail = morning.attempt_run(360, 1.52, 'shangchuan')
    assert status == 3
    assert '000017' in detail
    assert called['punch'] == 1
    assert done == []
    assert db.list_server_feedback(openid)[0]['retcode'] == '000017'


def test_repair_run_dry_run_device_no_write(env):
    tmp, cfg, openid = env
    cfg_path = tmp / 'config/sportrun.json'
    bad = dict(cfg)
    bad['ua'] = 'Mozilla/5.0 (Linux; Android 12; NOH-AN00) MiniProgramEnv/Windows'
    cfg_path.write_text(json.dumps(bad), encoding='utf-8')
    before = cfg_path.read_bytes()
    rc = repair.run_repair(['device'], dry_run=True, quiet=True)
    assert rc == 0
    assert cfg_path.read_bytes() == before


def test_missing_effective_device_config_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'EXAMPLE_PATH', tmp_path / 'no-example.json')
    p = tmp_path / 'sportrun.json'
    p.write_text(json.dumps({'openid': 'x', 'userid': 'y'}), encoding='utf-8')
    cfg = device.load_effective_config(p)
    with pytest.raises(device.DeviceConfigError):
        device.from_config(cfg)


def test_partial_account_device_override_is_rejected(env):
    tmp, cfg, openid = env
    db.set_account(openid, {'extra': {'device': {'brand': 'Xiaomi'}}})
    with pytest.raises(device.DeviceConfigError):
        runner.reload_config(path=tmp / 'config/sportrun.json', require_identity=True)


def test_switch_between_account_device_overrides_is_coherent(env):
    tmp, cfg, openid = env
    b = 'oriDEVICE000000000000000008'
    db.register_account({'openid': b, 'userid': 'U8', 'schoolId': 'SH001005'})
    db.set_account(b, {'extra': {'device': {
        'brand': 'Xiaomi', 'model': 'M2012K11AC',
        'ua': 'Mozilla/5.0 (Linux; Android 13; M2012K11AC) MiniProgramEnv/android'}}})
    runner.reload_config(path=tmp / 'config/sportrun.json', require_identity=True)
    assert runner.MODEL == 'NOH-AN00'
    db.switch_account(b, cfg_path=tmp / 'config/sportrun.json')
    assert runner.MODEL == 'M2012K11AC'
    db.switch_account(openid, cfg_path=tmp / 'config/sportrun.json')
    assert runner.MODEL == 'NOH-AN00'


def test_punch_retry_000017_is_hard_failure(env, monkeypatch):
    tmp, cfg, openid = env
    calls = {'punch': 0}
    done = []
    line = {'retcode': '000000', 'lineId': 1, 'latitude': '1.0', 'longitude': '2.0',
            'lineArray': [{'deviceId': '1', 'latitude': '1.0', 'longitude': '2.0'}]}
    started = {'retcode': '000000', 'detailId': 'D2', 'lineArray': line['lineArray'],
               'minTime': '3.00', 'maxTime': '8.00', 'mileageTarget': 1.5}
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_run_line', lambda *a, **k: line)
    monkeypatch.setattr(runner, 'start_run', lambda *a, **k: started)
    monkeypatch.setattr(runner, 'stop_prereqs_ok', lambda: True)
    monkeypatch.setattr(runner, 'in_health_window', lambda: True)
    monkeypatch.setattr(runner, 'plan_duration', lambda *a, **k: 0.1)
    monkeypatch.setattr(runner.time, 'sleep', lambda *a, **k: None)
    monkeypatch.setattr(runner, 'mark_done', lambda *a, **k: done.append(1))
    monkeypatch.setattr(runner, 'stop_run', lambda *a, **k: {'retcode': '000000'})
    def punch(*a, **k):
        calls['punch'] += 1
        if calls['punch'] == 1:
            return {'retcode': '000001', 'retmsg': 'temporary'}
        return {'retcode': '000017', 'retmsg': '非常用设备'}
    monkeypatch.setattr(runner, 'punch_card', punch)
    assert runner.do_run('shangchuan', 360, 1.52) is False
    assert calls['punch'] == 2
    assert done == []
    assert runner.LAST_RUN_RESULT['status'] == 'device_binding_rejected'
    assert runner.LAST_RUN_RESULT['punch_retcode'] == '000017'
    assert db.list_server_feedback(openid)[0]['retcode'] == '000017'


def test_residual_cleanup_stop_000017_is_hard_failure(env, monkeypatch):
    tmp, cfg, openid = env
    called = []
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_run_line',
                        lambda *a, **k: {'retcode': '000012', 'detailId': 'OLD', 'retmsg': 'residual'})
    monkeypatch.setattr(runner, 'clear_unfinished_run',
                        lambda *a, **k: {'retcode': '000017', 'retmsg': '非常用设备'})
    monkeypatch.setattr(runner, 'start_run', lambda *a, **k: called.append('start') or {})
    assert runner.do_run('shangchuan', 360, 1.52) is False
    assert called == []
    assert runner.LAST_RUN_RESULT['status'] == 'device_binding_rejected'
    assert runner.LAST_RUN_RESULT['residual_cleanup_retcode'] == '000017'
    assert db.list_server_feedback(openid)[0]['retcode'] == '000017'


def test_start_run_000017_is_hard_failure(env, monkeypatch):
    tmp, cfg, openid = env
    line = {'retcode': '000000', 'lineId': 1, 'latitude': '1.0', 'longitude': '2.0',
            'lineArray': [{'deviceId': '1', 'latitude': '1.0', 'longitude': '2.0'}]}
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_run_line', lambda *a, **k: line)
    monkeypatch.setattr(runner, 'stop_prereqs_ok', lambda: True)
    monkeypatch.setattr(runner, 'in_health_window', lambda: True)
    monkeypatch.setattr(runner, 'start_run', lambda *a, **k: {'retcode': '000017', 'retmsg': '非常用设备'})
    assert runner.do_run('shangchuan', 360, 1.52) is False
    assert runner.LAST_RUN_RESULT['status'] == 'device_binding_rejected'
    assert runner.LAST_RUN_RESULT['start_retcode'] == '000017'
    assert db.list_server_feedback(openid)[0]['retcode'] == '000017'


def test_stop_run_000017_is_hard_failure(env, monkeypatch):
    tmp, cfg, openid = env
    line = {'retcode': '000000', 'lineId': 1, 'latitude': '1.0', 'longitude': '2.0',
            'lineArray': [{'deviceId': '1', 'latitude': '1.0', 'longitude': '2.0'}]}
    started = {'retcode': '000000', 'detailId': 'D3', 'lineArray': line['lineArray'],
               'minTime': '3.00', 'maxTime': '8.00', 'mileageTarget': 1.5}
    done = []
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_run_line', lambda *a, **k: line)
    monkeypatch.setattr(runner, 'start_run', lambda *a, **k: started)
    monkeypatch.setattr(runner, 'stop_prereqs_ok', lambda: True)
    monkeypatch.setattr(runner, 'in_health_window', lambda: True)
    monkeypatch.setattr(runner, 'plan_duration', lambda *a, **k: 0.1)
    monkeypatch.setattr(runner.time, 'sleep', lambda *a, **k: None)
    monkeypatch.setattr(runner, 'punch_card', lambda *a, **k: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'stop_run', lambda *a, **k: {'retcode': '000017', 'retmsg': '非常用设备'})
    monkeypatch.setattr(runner, 'mark_done', lambda *a, **k: done.append(1))
    assert runner.do_run('shangchuan', 360, 1.52) is False
    assert done == []
    assert runner.LAST_RUN_RESULT['status'] == 'device_binding_rejected'
    assert runner.LAST_RUN_RESULT['stop_retcode'] == '000017'
    assert db.list_server_feedback(openid)[0]['retcode'] == '000017'


def test_upload_trajectory_000017_is_hard_failure(env, monkeypatch):
    tmp, cfg, openid = env
    line = {'retcode': '000000', 'lineId': 1, 'latitude': '1.0', 'longitude': '2.0',
            'lineArray': [{'deviceId': '1', 'latitude': '1.0', 'longitude': '2.0'}]}
    started = {'retcode': '000000', 'detailId': 'D4', 'lineArray': line['lineArray'],
               'minTime': '3.00', 'maxTime': '8.00', 'mileageTarget': 1.5}
    done = []
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_run_line', lambda *a, **k: line)
    monkeypatch.setattr(runner, 'start_run', lambda *a, **k: started)
    monkeypatch.setattr(runner, 'stop_prereqs_ok', lambda: True)
    monkeypatch.setattr(runner, 'in_health_window', lambda: True)
    monkeypatch.setattr(runner, 'plan_duration', lambda *a, **k: 0.1)
    monkeypatch.setattr(runner.time, 'sleep', lambda *a, **k: None)
    monkeypatch.setattr(runner, 'punch_card', lambda *a, **k: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'stop_run', lambda *a, **k: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_personal', lambda: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'upload_trajectory', lambda *a, **k: {'retcode': '000017', 'retmsg': '非常用设备'})
    monkeypatch.setattr(runner, 'mark_done', lambda *a, **k: done.append(1))
    assert runner.do_run('shangchuan', 360, 1.52) is False
    assert done == []
    assert runner.LAST_RUN_RESULT['status'] == 'device_binding_rejected'
    assert runner.LAST_RUN_RESULT['upload_retcode'] == '000017'
    assert db.list_server_feedback(openid)[0]['retcode'] == '000017'


def test_morning_punch_rejection_stop_failure_does_not_retry(env, monkeypatch):
    tmp, cfg, openid = env
    from sportrun import morning
    called = {'punch': 0, 'abort': 0}
    line = {'retcode': '000000', 'lineId': 1, 'latitude': '1.0', 'longitude': '2.0'}
    started = {'retcode': '000000', 'detailId': 'D5',
               'lineArray': [{'deviceId': '1', 'latitude': '1.0', 'longitude': '2.0'}],
               'minTime': '3.00', 'maxTime': '8.00', 'mileageTarget': 1.5}
    monkeypatch.setattr(morning, 'get_line_info', lambda campus: line)
    monkeypatch.setattr(morning, 'log_line', lambda *a, **k: None)
    monkeypatch.setattr(morning.A, 'get_time_status', lambda: {'retcode': '000000', 'swipeStatus': '1'})
    monkeypatch.setattr(morning.A, 'stop_prereqs_ok', lambda: True)
    monkeypatch.setattr(morning.A, 'start_run', lambda *a, **k: started)
    monkeypatch.setattr(morning.A, 'plan_duration', lambda *a, **k: 0.1)
    monkeypatch.setattr(morning.time, 'sleep', lambda *a, **k: None)
    monkeypatch.setattr(morning.A, 'build_meters_array', lambda *a, **k: ([], 10.0, 1, 1.0))
    monkeypatch.setattr(morning.A, 'stop_run', lambda *a, **k: {'retcode': '999999', 'retmsg': 'stop failed'})
    def punch(*a, **k):
        called['punch'] += 1
        return {'retcode': '000017', 'retmsg': '非常用设备'}
    monkeypatch.setattr(morning.A, 'punch_card', punch)
    monkeypatch.setattr(morning.A, 'acquire_run_lock', lambda: object())
    monkeypatch.setattr(morning.A, 'release_run_lock', lambda lock: None)
    monkeypatch.setattr(morning.A, '_abort_active_run',
                        lambda: called.__setitem__('abort', called['abort'] + 1) if morning.A._ACTIVE_DETAIL else None)
    status, detail = morning.attempt_run(360, 1.52, 'shangchuan')
    assert status == 3
    assert called['punch'] == 1
    assert morning.A._ACTIVE_DETAIL is None
    assert called['abort'] == 0


def _morning_upload_fixture(env, monkeypatch):
    tmp, cfg, openid = env
    from sportrun import morning
    line = {'retcode': '000000', 'lineId': 1, 'latitude': '1.0', 'longitude': '2.0'}
    started = {'retcode': '000000', 'detailId': 'D6',
               'lineArray': [{'deviceId': '1', 'latitude': '1.0', 'longitude': '2.0'}],
               'minTime': '3.00', 'maxTime': '8.00', 'mileageTarget': 1.5}
    monkeypatch.setattr(morning, 'get_line_info', lambda campus: line)
    monkeypatch.setattr(morning, 'log_line', lambda *a, **k: None)
    monkeypatch.setattr(morning.A, 'get_time_status', lambda: {'retcode': '000000', 'swipeStatus': '1'})
    monkeypatch.setattr(morning.A, 'stop_prereqs_ok', lambda: True)
    monkeypatch.setattr(morning.A, 'start_run', lambda *a, **k: started)
    monkeypatch.setattr(morning.A, 'plan_duration', lambda *a, **k: 0.1)
    monkeypatch.setattr(morning.time, 'sleep', lambda *a, **k: None)
    monkeypatch.setattr(morning.A, 'build_meters_array', lambda *a, **k: ([], 10.0, 1, 1.0))
    monkeypatch.setattr(morning.A, 'build_runpoints', lambda *a, **k: '')
    monkeypatch.setattr(morning.A, 'stop_run', lambda *a, **k: {'retcode': '000000'})
    monkeypatch.setattr(morning.A, 'punch_card', lambda *a, **k: {'retcode': '000000'})
    monkeypatch.setattr(morning.A, 'get_home', lambda: {'retcode': '000000'})
    monkeypatch.setattr(morning.A, 'acquire_run_lock', lambda: object())
    monkeypatch.setattr(morning.A, 'release_run_lock', lambda lock: None)
    monkeypatch.setattr(morning.A, '_abort_active_run', lambda: None)
    return morning, openid


def test_morning_upload_000017_is_hard_failure(env, monkeypatch):
    morning, openid = _morning_upload_fixture(env, monkeypatch)
    done = []
    monkeypatch.setattr(morning.A, 'upload_trajectory', lambda *a, **k: {'retcode': '000017', 'retmsg': '非常用设备'})
    monkeypatch.setattr(morning.A, 'mark_done', lambda *a, **k: done.append(1))
    status, detail = morning.attempt_run(360, 1.52, 'shangchuan')
    assert status == 3
    assert '000017' in detail
    assert done == []
    assert morning.A.LAST_RUN_RESULT['status'] == 'device_binding_rejected'
    assert db.list_server_feedback(openid)[0]['retcode'] == '000017'


def test_morning_upload_transient_failure_not_device_rejection(env, monkeypatch):
    morning, openid = _morning_upload_fixture(env, monkeypatch)
    done = []
    monkeypatch.setattr(morning.A, 'upload_trajectory', lambda *a, **k: {'retcode': '999999', 'retmsg': '上传失败'})
    monkeypatch.setattr(morning.A, 'mark_done', lambda *a, **k: done.append(1))
    status, detail = morning.attempt_run(360, 1.52, 'shangchuan')
    assert status == 0
    assert done == [1]
    assert 'device' not in str(morning.A.LAST_RUN_RESULT.get('status', ''))


IOS_WEIXIN_UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 27_3 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.81(0x1800512c) NetType/4G Language/zh_CN'


def test_real_ios_weixin_ua_without_android_marker_is_valid():
    profile = device.DeviceProfile('iPhone', 'iPhone Air<iPhone18,4>', IOS_WEIXIN_UA)
    assert device.profile_issues(profile) == []
    assert device.build_profile('iPhone', 'iPhone Air<iPhone18,4>', IOS_WEIXIN_UA) == profile


def test_ios_weixin_ua_accepts_apple_or_iphone_brand():
    assert device.profile_issues(device.DeviceProfile('Apple', 'iPhone Air', IOS_WEIXIN_UA)) == []
    assert device.profile_issues(device.DeviceProfile('iPhone', 'iPhone Air<iPhone18,4>', IOS_WEIXIN_UA)) == []


def test_ios_weixin_ua_still_requires_apple_or_iphone_brand():
    profile = device.DeviceProfile('Xiaomi', 'M2012K11AC', IOS_WEIXIN_UA)
    assert any('不是 Apple/iPhone' in x for x in device.profile_issues(profile))
