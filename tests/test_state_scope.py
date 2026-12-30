import json
from datetime import date

import pytest

from sportrun import runner as R


@pytest.fixture
def state_env(tmp_path, monkeypatch):
    monkeypatch.setattr(R, 'STATE', tmp_path / 'sportrun_state.json')
    monkeypatch.setattr(R, 'LOG', tmp_path / 'run.log')
    monkeypatch.setattr(R, 'log', lambda *a, **k: None)
    monkeypatch.setattr(R, 'OPENID', 'openid-A')
    monkeypatch.setattr(R, 'USERID', 'userid-A')
    yield tmp_path


def test_state_isolated_per_account(state_env):
    R.mark_done('health', {'detailId': 'd-A'})
    assert R.today_state()['health']['detailId'] == 'd-A'
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(R, 'OPENID', 'openid-B')
    monkeypatch.setattr(R, 'USERID', 'userid-B')
    assert R.today_state() == {}
    R.mark_done('morning', {'detailId': 'm-B'})
    assert R.today_state()['morning']['detailId'] == 'm-B'
    monkeypatch.setattr(R, 'OPENID', 'openid-A')
    monkeypatch.setattr(R, 'USERID', 'userid-A')
    assert R.today_state()['health']['detailId'] == 'd-A'
    monkeypatch.undo()


def test_legacy_unowned_state_archived_and_ignored(state_env):
    today = date.today().isoformat()
    (state_env / 'sportrun_state.json').write_text(json.dumps(
        {'date': today, 'health': {'detailId': 'old', 'mileage': 1.52}}), encoding='utf-8')
    assert R.today_state() == {}
    arch = state_env / ('sportrun_state.legacy-%s.json' % today.replace('-', ''))
    assert arch.exists()
    assert json.loads(arch.read_text(encoding='utf-8'))['health']['detailId'] == 'old'
    fresh = json.loads((state_env / 'sportrun_state.json').read_text(encoding='utf-8'))
    assert fresh.get('accounts') == {}


def test_legacy_owned_state_used_for_same_account(state_env):
    today = date.today().isoformat()
    (state_env / 'sportrun_state.json').write_text(json.dumps(
        {'date': today, 'openid': 'openid-A', 'health': {'detailId': 'mine'}}), encoding='utf-8')
    assert R.today_state()['health']['detailId'] == 'mine'
