import json
from pathlib import Path
ws = Path(r"C:\Users\PC\Documents\deepseek-harness\default-workspace\scan")
for name in ['dir_sizes.json','top_files.json','system.json','installed_programs.json','ext_stats.json']:
    p = ws/name
    if not p.exists(): continue
    try: data = json.loads(p.read_text(encoding='utf-8-sig', errors='replace'))
    except Exception as e: print("ERR", name, e); continue
    txt = json.dumps(data, ensure_ascii=False, indent=1)
    lines = [l.strip() for l in txt.splitlines() if 'hermes' in l.lower()]
    print("="*30, name, "hits", len(lines))
    for l in lines[:120]: print(l[:300])
