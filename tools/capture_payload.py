import json, re, sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path('src').resolve()))
import sportrun.runner as R
import sportrun.api as A

print('=== runner HEADERS ===')
print(json.dumps(getattr(R, 'HEADERS', {}), ensure_ascii=False))
print('=== meter sample ===')
ma, total_m, seq_sum, times_sum = R.build_meters_array(500.0, 1520.0, datetime.now())
print('count=%d total_m=%.1f seq=%d times=%.0f' % (len(ma), total_m, seq_sum, times_sum))
print('first:', json.dumps(ma[0], ensure_ascii=False))
print('mid:', json.dumps(ma[len(ma)//2], ensure_ascii=False))

def keys(fn):
    src = Path(fn[0]).read_text(encoding='utf-8')
    m = re.search(r'def %s\(.*?\n(.*?)(?=\ndef |\nclass )' % fn[1], src, re.S)
    if not m:
        return []
    body = m.group(1)
    return sorted(set(re.findall(r"'([a-zA-Z][a-zA-Z0-9_]*)'\s*:", body)))

for fn in [('src/sportrun/api.py','start_run'), ('src/sportrun/api.py','punch_card'), ('src/sportrun/api.py','stop_run'),
           ('src/sportrun/api.py','get_home'), ('src/sportrun/runner.py','post')]:
    print('=== %s keys: %s' % (fn[1], keys(fn)))
