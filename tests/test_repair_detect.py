import json

from sportrun import db
from sportrun import repair


def test_detect_unknown_target(capsys):
    assert repair.main(['detect', 'no-such-target']) == 2
    assert '未知 target' in capsys.readouterr().out


def test_detect_all_with_mocks(monkeypatch, capsys):
    for target in repair.DETECT_TARGETS:
        monkeypatch.setitem(repair.DETECTORS, target,
                            lambda target=target: repair._item(target, 'ok', 'mock-ok'))
    assert repair.main(['detect']) == 0
    out = capsys.readouterr().out
    assert '全部通过' in out


def test_detect_failure_exit_code(monkeypatch):
    monkeypatch.setitem(repair.DETECTORS, 'config', lambda: repair._item('config', 'fail', 'bad'))
    monkeypatch.setattr(repair, 'DETECT_TARGETS', ['config'])
    assert repair.main(['detect', 'config']) == 1


def test_repair_config_fills_defaults(tmp_path, monkeypatch):
    cfg = tmp_path / 'sportrun.json'
    cfg.write_text(json.dumps({'openid': 'x'}), encoding='utf-8')
    monkeypatch.setattr(repair, 'CFG_PATH', cfg)
    item = repair.repair_config()
    assert item['status'] == 'ok'
    data = json.loads(cfg.read_text(encoding='utf-8'))
    assert data['campus_default'] == 'shangchuan'
    assert data['pace'] == '6:00'
    assert data['km'] == 1.52


def test_repair_db_reconciles(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'SUBS_DIR', tmp_path / 'db' / 'accounts')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    db.ensure_master()
    db.ensure_account('openid-repair', 'user-repair')
    conn = db._master()
    try:
        conn.execute("DELETE FROM accounts WHERE openid=?", ('openid-repair',))
        conn.commit()
    finally:
        conn.close()
    item = repair.repair_db()
    assert item['status'] == 'ok'
    assert db._owner_of('openid-repair')


def test_repair_audit_backup_broken(tmp_path, monkeypatch):
    from sportrun import opsec
    (tmp_path / 'work').mkdir()
    monkeypatch.setattr(opsec, 'AUDIT', tmp_path / 'work' / 'audit.jsonl')
    monkeypatch.setattr(opsec, 'WORK', tmp_path / 'work')
    monkeypatch.setattr(opsec, 'AUDIT_KEY', tmp_path / 'work' / '.audit.key')
    monkeypatch.setattr(opsec, 'ROOT', tmp_path)
    monkeypatch.setattr(repair, 'ROOT', tmp_path)
    (tmp_path / 'work' / 'audit.jsonl').write_text('not-json' + chr(10), encoding='utf-8')
    item = repair.repair_audit()
    assert item['status'] == 'warn'
    assert not list((tmp_path / 'work').glob('audit.broken-*.jsonl'))
    item = repair.repair_audit(force=True)
    assert item['status'] == 'ok'
    assert list((tmp_path / 'work').glob('audit.broken-*.jsonl'))
