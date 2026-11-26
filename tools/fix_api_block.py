from pathlib import Path
p = Path('sportrun_api.py')
src = p.read_text(encoding='utf-8')
start = src.index('    def find(self, name):')
end = src.index('def smoke(api):')
new_block = '''    def find(self, name):
        if name in REGISTRY:
            return REGISTRY[name]
        hits = [e for p, e in REGISTRY.items() if p.endswith('/' + name) or p.split('/')[-1] == name]
        return hits[0] if hits else None

    def resolve(self, v):
        """解析 $openid / $userid / $now / $campus.xxx.field 占位符。"""
        if not isinstance(v, str) or not v.startswith('$'):
            return v
        expr = v[1:]
        if expr == 'now':
            return int(time.time())
        cur = self.cfg
        for part in expr.split('.'):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return ''
        return cur

    def invoke(self, name, params=None, signed_override=None, sign_key_override=None):
        """按注册表调用任意接口。name 可为完整路径或接口名（如 getHome）。"""
        e = self.find(name)
        if not e:
            return {'error': 'unknown endpoint: %s' % name}
        merged = {}
        for k, v in (e.get('defaults') or {}).items():
            merged[k] = self.resolve(v)
        merged.update(params or {})
        for k in ('openid', 'userid', 'brand', 'model'):
            if k in (e.get('params') or []) and (not merged.get(k)) and self.cfg.get(k):
                merged[k] = self.cfg[k]
        if e.get('sign_key') and e.get('sign_fields'):
            base = {}
            for fld in e['sign_fields']:
                v = merged.get(fld)
                if v is None:
                    v = self.val(fld)
                    if v != '' and v is not None:
                        merged[fld] = v
                base[fld] = v
            merged['sign'] = md5(sort_key(base, self.cfg.get(e['sign_key'], e['sign_key'])))
        elif signed_override:
            base = {k: merged.get(k) for k in signed_override}
            key = self.cfg.get(sign_key_override or 'datakey', sign_key_override or self.cfg.get('datakey'))
            merged['sign'] = md5(sort_key(base, key))
        if e.get('transport') == 'query':
            return self.request(e['path'], query=merged, method=e.get('method', 'POST'))
        return self.request(e['path'], data=merged, method=e.get('method', 'POST'))


'''
p.write_text(src[:start] + new_block + src[end:], encoding='utf-8')
print('fixed, size', len(p.read_text(encoding='utf-8')))
