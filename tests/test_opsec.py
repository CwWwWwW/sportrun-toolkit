import json

import pytest

from sportrun import opsec


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    work = tmp_path / 'work'
    work.mkdir()
    monkeypatch.setattr(opsec, 'WORK', work)
    monkeypatch.setattr(opsec, 'AUDIT', work / 'audit.jsonl')
    monkeypatch.setattr(opsec, 'ROOT', tmp_path)
    cfg = tmp_path / 'config' / 'sportrun.json'
    cfg.parent.mkdir()
    cfg.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(opsec, 'CONFIG', cfg)
    return tmp_path


def test_validate_profile_good():
    preset = opsec.PROFILE_PRESETS[0]
    cfg = {'brand': preset['brand'], 'model': preset['model'], 'ua': preset['ua']}
    assert opsec.validate_profile(cfg) == []


def test_validate_profile_rejects_windows_ua():
    cfg = {'brand': 'Xiaomi', 'model': 'M2012K11AC', 'ua': 'Mozilla/5.0 ... MiniProgramEnv/Windows'}
    issues = opsec.validate_profile(cfg)
    assert any('Windows' in i for i in issues)


def test_audit_chain_and_tamper_detection(sandbox):
    h1 = opsec.audit_event('test', {'a': 1, 'openid': 'ori0t5WURq9DdHgFN84uJ1t4fWwk'})
    h2 = opsec.audit_event('test2', {'b': 2})
    assert h1 and h2 and h1 != h2
    ok = opsec.verify_audit()
    assert ok['ok'] is True and ok['events'] == 2
    lines = opsec.AUDIT.read_text(encoding='utf-8').splitlines()
    ev = json.loads(lines[0])
    ev['detail'] = {'a': 999}
    lines[0] = json.dumps(ev, ensure_ascii=False, sort_keys=True)
    opsec.AUDIT.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    bad = opsec.verify_audit()
    assert bad['ok'] is False


def test_audit_redacts_sensitive_detail(sandbox):
    opsec.audit_event('test', {'openid': 'ori0t5WURq9DdHgFN84uJ1t4fWwk'})
    text = opsec.AUDIT.read_text(encoding='utf-8')
    assert 'ori0t5WURq9DdHgFN84uJ1t4fWwk' not in text


def test_purge_removes_runtime_artifacts(sandbox):
    (opsec.WORK / 'a.log').write_text('x', encoding='utf-8')
    (opsec.WORK / 'shot.png').write_text('x', encoding='utf-8')
    (opsec.WORK / 'keep.json').write_text('{}', encoding='utf-8')
    res = opsec.purge(delete_work=False, remove_tasks=False)
    assert not (opsec.WORK / 'a.log').exists()
    assert not (opsec.WORK / 'shot.png').exists()
    assert any('keep' not in r for r in res['removed'])


def test_trace_report_offline(sandbox):
    rep = opsec.trace_report(api=None)
    assert 'local_traces' in rep and isinstance(rep['local_traces'], list)
    assert 'notes' in rep
