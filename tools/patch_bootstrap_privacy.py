from pathlib import Path
p = Path('src/sportrun/bootstrap.py')
s = p.read_text(encoding='utf-8')
old = """    required = [k for k in ok.keys() if k != 'debugger_running']
    if all(ok[k] for k in required):
        log('全部完成。可以运行: sportrun run --check / sportrun run --run --campus shangchuan')
        return 0"""
new = """    required = [k for k in ok.keys() if k != 'debugger_running']
    if all(ok[k] for k in required):
        try:
            from . import privacy
            log('配置加固: %s' % privacy.harden_config())
            log('日志脱敏: %s' % json.dumps(privacy.scrub_logs(), ensure_ascii=False)[:300])
        except Exception as e:
            log('隐私加固步骤失败（不影响主流程）: %s' % e)
        log('全部完成。可以运行: sportrun run --check / sportrun run --run --campus shangchuan')
        return 0"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('bootstrap privacy hook added')
