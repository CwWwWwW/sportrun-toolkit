from pathlib import Path

# ---- webui _save scope/validation + audit cache ----
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')
old = '''    def _save(self, form):
        cfg = load_cfg()
        changed = []
        for group, fields in FIELD_GROUPS:
            for key, label, kind, secret, help_text, options in fields:
                if key not in form and kind != 'checkbox':
                    continue
                if kind == 'secret':
                    val = form.get(key, '')
                    if not val:
                        continue
                    set_nested(cfg, key, val)
                elif kind == 'checkbox':
                    set_nested(cfg, key, bool(form.get(key)))
                elif key == 'km':
                    set_nested(cfg, key, float(form.get(key) or 0))
                else:
                    val = form.get(key, '').strip()
                    if key == 'proxies' and val:
                        val = json.loads(val)
                    if key == 'ua' and val and 'MiniProgramEnv/android' not in val:
                        return '保存失败：UA 必须包含 MiniProgramEnv/android'
                    set_nested(cfg, key, val)
                changed.append(label)
        save_cfg(cfg)
        try:
            from . import privacy
            privacy.harden_config(CONFIG)
        except Exception:
            pass
        self._audit('web_save', {'changed': changed})
        return '已保存 %d 项配置' % len(changed)
'''
new = '''    def _save(self, form):
        cfg = load_cfg()
        changed = []
        scope = form.get('scope', '')
        account_groups = ('账号', '签名凭据', '设备与环境')
        if scope == 'account':
            groups = [g for g in FIELD_GROUPS if g[0] in account_groups]
        elif scope == 'run':
            groups = [g for g in FIELD_GROUPS if g[0] not in account_groups]
        else:
            groups = FIELD_GROUPS
        for group, fields in groups:
            for key, label, kind, secret, help_text, options in fields:
                if kind == 'checkbox':
                    old_val = bool(get_nested(cfg, key))
                    val = bool(form.get(key))
                    if val != old_val:
                        set_nested(cfg, key, val)
                        changed.append(label)
                    continue
                if key not in form:
                    continue
                val = form.get(key, '').strip()
                if not val:
                    continue  # 留空=不修改
                if key == 'km':
                    try:
                        num = float(val)
                    except ValueError:
                        return '保存失败：里程必须是数字'
                    if not (1.5 <= num <= 10):
                        return '保存失败：里程必须在 1.5-10 km 之间'
                    set_nested(cfg, key, num)
                elif key == 'pace':
                    import re as _re
                    mm = _re.fullmatch(r'(\\d{1,2}):(\\d{2})', val)
                    if not mm:
                        return '保存失败：配速格式应为 MM:SS'
                    sec = int(mm.group(1)) * 60 + int(mm.group(2))
                    if mm.group(2) >= '60' or not (180 <= sec <= 480):
                        return '保存失败：配速需在 3:00-8:00 之间'
                    set_nested(cfg, key, val)
                elif key == 'proxies':
                    try:
                        obj = json.loads(val)
                    except ValueError:
                        return '保存失败：代理必须是合法 JSON'
                    if not isinstance(obj, dict):
                        return '保存失败：代理必须是 JSON 对象'
                    set_nested(cfg, key, obj)
                elif key == 'ua':
                    if 'MiniProgramEnv/android' not in val:
                        return '保存失败：UA 必须包含 MiniProgramEnv/android'
                    set_nested(cfg, key, val)
                else:
                    set_nested(cfg, key, val)
                changed.append(label)
        try:
            save_cfg(cfg)
        except Exception as e:
            return '保存失败：%s' % e
        try:
            from . import privacy
            privacy.harden_config(CONFIG)
        except Exception:
            pass
        self._audit('web_save', {'changed': changed})
        return '已保存 %d 项配置' % len(changed)
'''
assert old in s
s = s.replace(old, new)

# audit cache in ui_status
old = '''def ui_status():
    cfg = load_cfg()'''
new = '''_AUDIT_CACHE = {'ts': 0.0, 'val': {}}


def ui_status():
    cfg = load_cfg()'''
assert old in s
s = s.replace(old, new)
old = '''    try:
        from . import opsec
        status['audit'] = opsec.verify_audit()
    except Exception:
        pass'''
new = '''    try:
        if time.time() - _AUDIT_CACHE['ts'] > 10:
            from . import opsec
            _AUDIT_CACHE['val'] = opsec.verify_audit()
            _AUDIT_CACHE['ts'] = time.time()
        status['audit'] = _AUDIT_CACHE['val']
    except Exception:
        pass'''
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('webui save/audit patched')

# ---- opsec audit lock ----
p = Path('src/sportrun/opsec.py')
s = p.read_text(encoding='utf-8')
if 'import threading' not in s:
    s = s.replace('import json, hashlib, os, sys, time', 'import hashlib, json, os, sys, threading, time')
old = '''def audit_event(kind, detail=None):
    """追加防篡改哈希链事件：hash = sha256(prev_hash + 规范化内容)。"""
    from . import privacy
    WORK.mkdir(parents=True, exist_ok=True)
    prev = _last_hash()
    body = {'ts': datetime.now().isoformat(timespec='seconds'), 'kind': kind,
            'detail': privacy.redact_obj(detail or {}), 'prev': prev}
    canon = json.dumps(body, ensure_ascii=False, sort_keys=True)
    body['hash'] = _sha256(prev + canon)
    with open(AUDIT, 'a', encoding='utf-8') as f:
        f.write(json.dumps(body, ensure_ascii=False, sort_keys=True) + '\\n')
    return body['hash']
'''
new = '''_AUDIT_LOCK = threading.Lock()


def audit_event(kind, detail=None):
    """追加防篡改哈希链事件：hash = sha256(prev_hash + 规范化内容)。"""
    from . import privacy
    with _AUDIT_LOCK:
        WORK.mkdir(parents=True, exist_ok=True)
        prev = _last_hash()
        body = {'ts': datetime.now().isoformat(timespec='seconds'), 'kind': kind,
                'detail': privacy.redact_obj(detail or {}), 'prev': prev}
        canon = json.dumps(body, ensure_ascii=False, sort_keys=True)
        body['hash'] = _sha256(prev + canon)
        with open(AUDIT, 'a', encoding='utf-8') as f:
            f.write(json.dumps(body, ensure_ascii=False, sort_keys=True) + '\\n')
        return body['hash']
'''
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('opsec audit locked')
