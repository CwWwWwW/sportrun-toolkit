import re, json
from pathlib import Path

files = {
 'main': Path('app_src_v58/app-service.js').read_text(encoding='utf-8', errors='replace'),
 'module-run': Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace'),
}
spec = {}
for src, js in files.items():
    for m in re.finditer(r'wx\.request\(\{url:[^"]*?"(/f/[A-Za-z0-9_/]+)', js):
        ep = m.group(1)
        start = m.start()
        window = js[max(0, start-2200):start]
        rec = spec.setdefault(ep, {'path': ep, 'sources': [], 'methods': set(),
                                   'params': set(), 'sign_key': None, 'sign_fields': None})
        if src not in rec['sources']:
            rec['sources'].append(src)
        method = 'POST'
        mm = re.search(r'method:\s*"GET"', js[start:start+400])
        if mm:
            method = 'GET'
        rec['methods'].add(method)
        # 找 data: 变量或内联
        dm = re.search(r'data:\s*([A-Za-z_$][\w$]*)', js[start:start+400])
        if dm:
            var = dm.group(1)
            # 在 window 中找 var.xxx= 赋值
            for am in re.finditer(r'\b' + re.escape(var) + r'\.(\w+)\s*=', window):
                rec['params'].add(am.group(1))
        # 签名：window 里最后一个 sortKey( 调用
        sk = list(re.finditer(r'sortKey\(([^;]{0,120}?)\)', window))
        if sk:
            call = sk[-1].group(1)
            # 第二个参数通常为 key
            parts = [p.strip() for p in call.split(',')]
            if len(parts) >= 2:
                keyarg = parts[1]
                if 'datakey' in keyarg:
                    rec['sign_key'] = 'datakey'
                elif len(keyarg) > 10 and keyarg.startswith('"'):
                    rec['sign_key'] = keyarg.strip('"')
                else:
                    rec['sign_key'] = keyarg
            # 第一个参数是 obj 变量，找该变量的字段赋值
            obj = parts[0]
            if re.fullmatch(r'[A-Za-z_$][\w$]*', obj):
                fields = re.findall(r'\b' + re.escape(obj) + r'\.(\w+)\s*=', window[-1600:])
                rec['sign_fields'] = sorted(set(fields))
out = []
for ep, rec in sorted(spec.items()):
    rec['sources'] = sorted(rec['sources'])
    rec['methods'] = sorted(rec['methods'])
    rec['params'] = sorted(rec['params'])
    out.append(rec)
Path('data/api_spec_raw.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print('endpoints with request calls:', len(out))
for r in out:
    print(r['path'], '|', ','.join(r['methods']), '| signkey=', r['sign_key'], '| fields=', r['sign_fields'], '| params=', r['params'][:12])
