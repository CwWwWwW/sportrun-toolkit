import json
from pathlib import Path
BT = chr(96)
eps = json.loads(Path('data/sportrun_endpoints.json').read_text(encoding='utf-8'))
lines = []
lines.append('# SportRun 接口清单（83 个 /f/api 接口）')
lines.append('')
lines.append('> 来源：主包 app-service.js + 跑步分包 module-run/app-service.js 静态提取；签名规则来自动态调试与接口复现。')
lines.append('> sign_key 为 datakey/linekey 的接口必须带 sign；未标注的按无签名或待验证处理。')
lines.append('')
lines.append('| # | 接口 | 方法 | 签名 key | 签名覆盖字段 | 主要参数 | 已验证 | 危险(会改数据) | 备注 |')
lines.append('|---|------|------|----------|--------------|----------|--------|----------------|------|')
for i, e in enumerate(eps, 1):
    sign = e.get('sign_key') or '-'
    fields = ', '.join(e.get('sign_fields') or []) or '-'
    params = ', '.join((e.get('params') or [])[:10]) or '-'
    ver = e.get('verified') or '-'
    danger = '是' if e.get('danger') else ''
    note = (e.get('note') or '').replace('|', '/')
    lines.append('| %d | %s%s%s | %s | %s | %s | %s | %s | %s | %s |' % (
        i, BT, e['path'], BT, e.get('method', 'POST'), sign, fields, params, ver, danger, note))
lines.append('')
lines.append('## 已通过只读自检的接口')
lines.append('')
for e in eps:
    if e.get('verified'):
        lines.append('- %s -> retcode=%s' % (e['path'], e['verified']))
Path('docs/接口清单.md').write_text('\n'.join(lines), encoding='utf-8')
print('written 接口清单.md endpoints=%d' % len(eps))
