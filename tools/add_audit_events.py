from pathlib import Path

def patch(path, pairs):
    p = Path(path); s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s: print('WARN missing %s: %r' % (path, a[:60]))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8'); print('patched', path)

patch('src/sportrun/runner.py', [
 ("    log('=== 完成 ===' if ok else '=== 失败 ===')\n    return ok",
  "    log('=== 完成 ===' if ok else '=== 失败 ===')\n    try:\n        opsec.audit_event('run_health' if ok else 'run_health_failed', {'campus': campus, 'ok': ok, 'detailId': detail_id, 'mileage': mileage, 'duration': round(time.time() - t0)})\n    except Exception:\n        pass\n    return ok"),
])

patch('src/sportrun/morning.py', [
 ("    A.log('=== 晨跑结束 status=%s detail=%s ===' % (status, detail))",
  "    A.log('=== 晨跑结束 status=%s detail=%s ===' % (status, detail))\n    try:\n        from . import opsec\n        opsec.audit_event('run_morning' if status == 0 else 'run_morning_failed', {'status': status, 'detail': str(detail)[:200]})\n    except Exception:\n        pass"),
])

patch('src/sportrun/credentials.py', [
 ("    print('已更新', CFG_PATH)\n    return 0",
  "    print('已更新', CFG_PATH)\n    try:\n        from . import opsec\n        opsec.audit_event('credentials_refresh', {'openid_changed': old[0] != cfg.get('openid'), 'userid_changed': old[1] != cfg.get('userid')})\n    except Exception:\n        pass\n    return 0"),
])

patch('src/sportrun/keys.py', [
 ("        print('已更新', CFG_PATH)",
  "        print('已更新', CFG_PATH)\n        try:\n            from . import opsec\n            opsec.audit_event('keys_refresh', {'changed': True, 'datakey_changed': bool(datakey), 'linekey_changed': bool(linekey)})\n        except Exception:\n            pass"),
])
print('done')