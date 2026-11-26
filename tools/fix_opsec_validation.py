from pathlib import Path
p = Path('tests/test_opsec.py')
s = p.read_text(encoding='utf-8')
s = s.replace("    monkeypatch.setattr(opsec, 'ROOT', tmp_path)",
              "    monkeypatch.setattr(opsec, 'ROOT', tmp_path)\n    cfg = tmp_path / 'config' / 'sportrun.json'\n    cfg.parent.mkdir()\n    cfg.write_text('{}', encoding='utf-8')\n    monkeypatch.setattr(opsec, 'CONFIG', cfg)")
p.write_text(s, encoding='utf-8')

p = Path('src/sportrun/bootstrap.py')
s = p.read_text(encoding='utf-8')
old = """    if all(ok[k] for k in required):
        try:
            from . import privacy
            log('配置加固: %s' % privacy.harden_config())
            log('日志脱敏: %s' % json.dumps(privacy.scrub_logs(), ensure_ascii=False)[:300])
        except Exception as e:
            log('隐私加固步骤失败（不影响主流程）: %s' % e)
"""
new = """    if all(ok[k] for k in required):
        if do:
            try:
                from . import privacy
                log('配置加固: %s' % privacy.harden_config())
                log('日志脱敏: %s' % json.dumps(privacy.scrub_logs(), ensure_ascii=False)[:300])
            except Exception as e:
                log('隐私加固步骤失败（不影响主流程）: %s' % e)
"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('patched test + bootstrap check mode')