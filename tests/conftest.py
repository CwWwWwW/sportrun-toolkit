import os
import shutil
import tempfile
from pathlib import Path

# 每个测试进程使用独立 ROOT/WORK/DB，绝不写仓库真实 config/work/data。
_REPO = Path(__file__).resolve().parents[1]
_ROOT = Path(tempfile.mkdtemp(prefix='sportrun-root-test-'))
(_ROOT / 'config').mkdir(parents=True, exist_ok=True)
(_ROOT / 'work').mkdir(parents=True, exist_ok=True)
(_ROOT / 'data').mkdir(parents=True, exist_ok=True)
(_ROOT / 'tools').mkdir(parents=True, exist_ok=True)
for rel in ('config/sportrun.example.json', 'config/trajectory_template.json',
            'data/sportrun_endpoints.json', 'tools/WMPFDEBUGGER_PIN.json'):
    src = _REPO / rel
    if src.exists():
        shutil.copy2(src, _ROOT / rel)

os.environ['SPORTRUN_ROOT'] = str(_ROOT)
os.environ['SPORTRUN_DB_DIR'] = str(_ROOT / 'data' / 'db')
