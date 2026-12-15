from sportrun import runner as R
import pytest


@pytest.fixture(autouse=True)
def _runtime_context(monkeypatch):
    from sportrun import device
    profile = device.build_profile(
        'Xiaomi', 'M2012K11AC',
        'Mozilla/5.0 (Linux; Android 13; M2012K11AC) MiniProgramEnv/android')
    monkeypatch.setattr(R, 'OPENID', 'openid-test')
    monkeypatch.setattr(R, 'USERID', 'userid-test')
    monkeypatch.setattr(R, 'SCHOOL_ID', 'SH001005')
    monkeypatch.setattr(R, '_CFG', {'openid': 'openid-test', 'userid': 'userid-test',
                                    'schoolId': 'SH001005'})
    monkeypatch.setattr(R, 'DEVICE_PROFILE', profile)


def test_start_run_payload_uses_numeric_similarity(monkeypatch):
    captured = {}
    def fake_post(path, data, ua=True):
        captured['path'] = path
        captured['data'] = data
        return {'retcode': '000000'}
    monkeypatch.setattr(R, 'post', fake_post)
    R.start_run('shangchuan', {'lineId': '1'}, 31.280848, 121.656922)
    assert captured['path'] == '/f/api/startRun'
    assert captured['data']['runSimilarity'] == 0
    assert captured['data']['runEvidence'] == ''


def test_plan_duration_converts_minutes():
    d = R.plan_duration(360, 1.52, '3.00', '8.00', 1.5)
    assert 180 < d <= 475


def test_plan_duration_respects_pace_bounds():
    d = R.plan_duration(300, 1.52, '3.00', '8.00', 1.5)
    assert 1.52 * 180.0 < d < 1.52 * 480.0


def test_stop_run_uses_wxlogin_code(monkeypatch):
    captured = {}
    def fake_post(path, data, ua=True):
        captured.update(data)
        return {'retcode': '000000'}
    monkeypatch.setattr(R, 'get_wxlogin_code', lambda timeout=60: 'TESTCODE')
    monkeypatch.setattr(R, 'post', fake_post)
    R.stop_run('detail1', 1790000000, 1.52, [], 15)
    assert captured['openid'] == 'TESTCODE'
    base = {'openid': 'TESTCODE', 'detailId': 'detail1', 'longitude': '', 'latitude': '',
            'endTime': '1790000000', 'mileage': '1.52', 'runType': '1'}
    assert captured['sign'] == R.md5(R.sort_key(base, R.DATAKEY))


def test_stop_run_without_code_returns_no_code(monkeypatch):
    monkeypatch.setattr(R, 'get_wxlogin_code', lambda timeout=60: None)
    r = R.stop_run('d1', 1790000000, 1.52, [], 0)
    assert r['retcode'] == 'NO_CODE'


def test_clear_unfinished_run_uses_code(monkeypatch):
    captured = {}
    def fake_post(path, data, ua=True):
        captured.update(data)
        return {'retcode': '000000', 'retmsg': '执行成功！'}
    monkeypatch.setattr(R, 'post', fake_post)
    r = R.clear_unfinished_run('d1', code='CODE2')
    assert r['retcode'] == '000000'
    assert captured['openid'] == 'CODE2'
    assert captured['remarks'] == '结束上次跑步记录'
