import pytest

from sportrun import db, device, device_catalog, device_profiles, device_resolver


UA = 'Mozilla/5.0 (Linux; Android 16; M2012K11AC Build/TEST) MicroMessenger MiniProgramEnv/android'


@pytest.fixture
def resolver_env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'BACKUP_DIR', tmp_path / 'db-backups')
    db.ensure_master()
    openid = 'oriRESOLVE000000000000000001'
    db.register_account({'openid': openid, 'userid': 'U1', 'alias': 'acct', 'schoolId': 'SH001005'})
    device_profiles.mark_setup_required(openid, True, 'wmpf-account-ingest')
    cfg = {'api': 'https://example.test', 'datakey': 'KEY', 'openid': openid, 'userid': 'U1'}
    return openid, cfg


def _candidate(model, brand='Xiaomi', entry_id=None, diagnostic=False):
    return device_catalog.DeviceCandidate(
        brand=brand,
        model=model,
        user_agent=f'Mozilla/5.0 (Linux; Android 16; {model} Build/TEST) MicroMessenger MiniProgramEnv/android',
        platform_family='android',
        catalog_entry_id=entry_id or ('cat.' + model),
        option_path=('Android 手机', brand, '测试系列', model),
        marketing_name=model,
        hardware_id='',
        region='国行',
        source='catalog:test',
        confidence='high',
        diagnostic_only=diagnostic,
    )


def _response(retcode, retmsg=''):
    return {'ok': True, 'http_status': 200, 'parse_ok': True, 'body': {'retcode': retcode, 'retmsg': retmsg}}


def test_get_home_payload_signs_userid_openid_brand_then_adds_model(resolver_env):
    openid, cfg = resolver_env
    c1 = _candidate('MODEL-A')
    c2 = _candidate('MODEL-B')
    p1 = device_resolver.build_get_home_payload(cfg, {'openid': openid, 'userid': 'U1'}, c1)
    p2 = device_resolver.build_get_home_payload(cfg, {'openid': openid, 'userid': 'U1'}, c2)
    assert p1['sign'] == p2['sign']
    assert p1['model'] == 'MODEL-A' and p2['model'] == 'MODEL-B'
    assert p1['brand'] == 'Xiaomi' and p1['userid'] == 'U1' and p1['openid'] == openid
    apple = device_resolver.build_get_home_payload(cfg, {'openid': openid, 'userid': 'U1'}, _candidate('MODEL-A', brand='Apple'))
    assert apple['sign'] != p1['sign']


def test_verify_candidates_continues_after_000017_and_saves_verified(resolver_env):
    openid, cfg = resolver_env
    calls, sleeps = [], []

    def transport(cfg_, data, candidate):
        calls.append((candidate.brand, candidate.model))
        return _response('000017') if candidate.model == 'WRONG' else _response('000000')

    result = device_resolver.verify_candidates(
        cfg, {'openid': openid, 'userid': 'U1'}, [_candidate('WRONG'), _candidate('RIGHT')],
        transport=transport, sleep_fn=sleeps.append)
    assert result['status'] == 'verified'
    assert result['profile']['model'] == 'RIGHT'
    assert calls == [('Xiaomi', 'WRONG'), ('Xiaomi', 'RIGHT')]
    assert sleeps == [1.2]
    state = device_profiles.get_state(openid)
    assert state['device_setup_required'] is False
    assert len(state['profiles']) == 1 and state['profiles'][0]['status'] == 'verified'
    assert len(state['rejected']) == 1 and state['rejected'][0]['model'] == 'WRONG'
    profile = device.resolve_profile({'brand': 'fallback', 'model': 'fallback', 'ua': UA}, db.get_account(openid))
    assert (profile.brand, profile.model) == ('Xiaomi', 'RIGHT')


def test_all_candidates_rejected_is_slot_full(resolver_env):
    openid, cfg = resolver_env
    calls, sleeps = [], []

    def transport(cfg_, data, candidate):
        calls.append(candidate.model)
        return _response('000017', '当前设备型号为：%s，非用户常用设备' % candidate.model)

    result = device_resolver.verify_candidates(
        cfg, {'openid': openid, 'userid': 'U1'}, [_candidate('A'), _candidate('B')],
        transport=transport, sleep_fn=sleeps.append)
    assert result['status'] == 'no_match_or_slots_full'
    assert calls == ['A', 'B']
    assert sleeps == [1.2]
    state = device_profiles.get_state(openid)
    assert state['device_setup_required'] is True
    assert len(state['profiles']) == 0
    assert len(state['rejected']) == 2
    with pytest.raises(device.DeviceSetupRequiredError):
        device.resolve_profile({'brand': 'X', 'model': 'Y', 'ua': UA}, db.get_account(openid))


def test_000016_is_environment_rejection_and_does_not_try_next(resolver_env):
    openid, cfg = resolver_env
    calls = []

    def transport(cfg_, data, candidate):
        calls.append(candidate.model)
        return _response('000016', '环境异常')

    result = device_resolver.verify_candidates(
        cfg, {'openid': openid, 'userid': 'U1'}, [_candidate('A'), _candidate('B')], transport=transport)
    assert result['status'] == 'environment_rejected'
    assert calls == ['A']
    assert device_profiles.get_state(openid)['device_setup_required'] is True


def test_transport_error_retries_once_then_stops(resolver_env):
    openid, cfg = resolver_env
    calls, sleeps = [], []

    def transport(cfg_, data, candidate):
        calls.append(candidate.model)
        return {'ok': False, 'network_error': 'ConnectionError'}

    result = device_resolver.verify_candidates(
        cfg, {'openid': openid, 'userid': 'U1'}, [_candidate('A'), _candidate('B')],
        transport=transport, sleep_fn=sleeps.append)
    assert result['status'] == 'transport_error'
    assert calls == ['A', 'A']
    assert sleeps == [2.0]


@pytest.mark.parametrize('response', [
    {'ok': True, 'http_status': 502, 'parse_ok': False, 'body': None},
    {'ok': True, 'http_status': 200, 'parse_ok': False, 'body': None},
    {'ok': True, 'http_status': 400, 'parse_ok': True, 'body': {'retcode': '000000'}},
])
def test_http_5xx_and_non_json_stop_without_retry(resolver_env, response):
    openid, cfg = resolver_env
    calls = []
    result = device_resolver.verify_candidates(
        cfg, {'openid': openid, 'userid': 'U1'}, [_candidate('A')],
        transport=lambda *_args: calls.append(1) or response,
    )
    assert result['status'] == 'response_error'
    assert calls == [1]
    assert device_profiles.get_state(openid)['device_setup_required'] is True


def test_more_than_four_candidates_requires_narrowing(resolver_env):
    openid, cfg = resolver_env
    calls = []
    result = device_resolver.verify_candidates(
        cfg, {'openid': openid, 'userid': 'U1'}, [_candidate(str(i)) for i in range(5)],
        transport=lambda *a: calls.append(1) or _response('000000'))
    assert result['status'] == 'needs_more_information'
    assert calls == []


def test_diagnostic_candidate_never_verifies_or_saves(resolver_env):
    openid, cfg = resolver_env
    calls = []
    result = device_resolver.verify_candidates(
        cfg, {'openid': openid, 'userid': 'U1'}, [_candidate('microsoft', diagnostic=True)],
        transport=lambda *a: calls.append(1) or _response('000000'))
    assert result['status'] == 'diagnostic_only'
    assert calls == []
    assert device_profiles.get_state(openid)['profiles'] == []


def test_third_verified_profile_returns_warning(resolver_env):
    openid, cfg = resolver_env
    for model in ('ONE', 'TWO'):
        res = device_resolver.verify_candidates(
            cfg, {'openid': openid, 'userid': 'U1'}, [_candidate(model)],
            transport=lambda *a, m=model: _response('000000'), interval_seconds=0)
        assert res['status'] == 'verified'
    res = device_resolver.verify_candidates(
        cfg, {'openid': openid, 'userid': 'U1'}, [_candidate('THREE')],
        transport=lambda *a: _response('000000'), interval_seconds=0)
    assert res['status'] == 'verified'
    assert res['third_device_warning'] is True
    state = device_profiles.get_state(openid)
    assert len(state['profiles']) == 3


def test_third_device_warning_is_emitted_before_request_even_when_rejected(resolver_env):
    openid, cfg = resolver_env
    for model in ('ONE', 'TWO'):
        device_profiles.save_verified_profile(
            openid, _candidate(model), '000000'
        )
    events = []

    def transport(*_args):
        events.append('request')
        return _response('000017', '设备不符或槽位已满')

    result = device_resolver.verify_candidates(
        cfg, {'openid': openid, 'userid': 'U1'}, [_candidate('THREE')],
        transport=transport, warning_fn=events.append, interval_seconds=0,
    )
    assert events[0].startswith('[警告]')
    assert events[1] == 'request'
    assert result['status'] == 'no_match_or_slots_full'
    assert result['third_device_warning'] is True
    assert '槽位可能已满' in result['next_action']
