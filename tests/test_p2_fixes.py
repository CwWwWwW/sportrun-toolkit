import json
import re
from pathlib import Path


def _pin_path():
    return Path(__file__).resolve().parents[1] / 'tools' / 'WMPFDEBUGGER_PIN.json'


def test_pin_has_sha256_and_bootstrap_uses_it():
    from sportrun import bootstrap
    data = json.loads(_pin_path().read_text(encoding='utf-8'))
    assert re.fullmatch(r'[0-9a-f]{64}', data['sha256'])
    assert bootstrap.WMPFDBG_SHA == data['sha256']


def test_hmac_audit_roundtrip_and_tamper(tmp_path, monkeypatch):
    from sportrun import opsec
    monkeypatch.setattr(opsec, 'AUDIT', tmp_path / 'audit.jsonl')
    monkeypatch.setattr(opsec, 'WORK', tmp_path)
    monkeypatch.setattr(opsec, 'AUDIT_KEY', tmp_path / '.audit.key')
    opsec.audit_event('first', {'x': 1})
    opsec.audit_event('second', {'y': 2})
    assert opsec.verify_audit()['ok'] is True
    lines = (tmp_path / 'audit.jsonl').read_text(encoding='utf-8').splitlines()
    lines[-1] = lines[-1].replace('y": 2', 'y": 3')
    (tmp_path / 'audit.jsonl').write_text(chr(10).join(lines) + chr(10), encoding='utf-8')
    assert opsec.verify_audit()['ok'] is False


def test_launcher_rotating_writer(tmp_path):
    from sportrun.launcher import _RotatingWriter
    writer = _RotatingWriter(tmp_path / 'gui.log', max_bytes=100, backups=2)
    writer.write('x' * 150)
    writer.write('y')
    writer.flush()
    assert (tmp_path / 'gui.log').exists()
    assert (tmp_path / 'gui.log.1').exists()


def test_paths_env_override(monkeypatch, tmp_path):
    import importlib
    from sportrun import paths
    monkeypatch.setenv('SPORTRUN_ROOT', str(tmp_path))
    importlib.reload(paths)
    assert paths.ROOT == tmp_path.resolve()
    monkeypatch.delenv('SPORTRUN_ROOT', raising=False)
    importlib.reload(paths)
