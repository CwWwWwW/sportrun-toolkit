import json, re
from pathlib import Path
sources = {
 'app_src_v58/app-service.js': 'main',
 'app_src_module_run/module-run/app-service.js': 'module-run',
}
eps = {}
for f, tag in sources.items():
    js = Path(f).read_text(encoding='utf-8', errors='replace')
    for m in re.finditer(r'"(/f/[A-Za-z0-9_/]+(?:\?[^"]*)?)"', js):
        path = m.group(1).split('?')[0]
        info = eps.setdefault(path, {'path': path, 'count': 0, 'sources': []})
        info['count'] += 1
        if tag not in info['sources']:
            info['sources'].append(tag)
out = sorted(eps.values(), key=lambda x: x['path'])
Path('data/api_endpoints.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print('endpoints:', len(out))
for e in out: print(e['path'], e['count'], e['sources'])
