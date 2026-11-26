import json
from pathlib import Path
ws = Path(r"C:\Users\PC\Documents\deepseek-harness\default-workspace\scan")
kws = ['wechat','weixin','db','decrypt','sqlite','cipher','dump','wcdb','history','.hermes','hermes','WeChat','DB']
for name in ['top_files.json','dir_sizes.json']:
    p = ws/name
    data = json.loads(p.read_text(encoding='utf-8-sig', errors='replace'))
    print("="*40, name, "entries", len(data))
    seen = set()
    for item in data:
        path = item.get('Path','')
        low = path.lower()
        if any(k.lower() in low for k in ['wechat','weixin','decrypt','sqlite','cipher','wcdb','wx','db']) and path not in seen:
            seen.add(path)
            print(path, item.get('SizeMB',''), item.get('MB',''))
    print("hits", len(seen))
