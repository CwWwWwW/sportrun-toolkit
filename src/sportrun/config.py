"""统一配置加载（config/sportrun.json，兼容 example 模板）。"""
import json
from pathlib import Path

from .paths import ROOT
CONFIG_DIR = ROOT / 'config'
CONFIG_PATH = CONFIG_DIR / 'sportrun.json'
EXAMPLE_PATH = CONFIG_DIR / 'sportrun.example.json'


def read_json_file(path):
    """读取 JSON：兼容 UTF-8 BOM 与 GBK/ANSI（记事本默认）。"""
    raw = Path(path).read_bytes()
    last = None
    for enc in ('utf-8-sig', 'utf-8', 'gbk'):
        try:
            return json.loads(raw.decode(enc))
        except Exception as e:
            last = e
    raise last


def load(path=None):
    """读取配置：example 作为默认值，真实 config 覆盖。"""
    cfg = {}
    for p in (EXAMPLE_PATH, CONFIG_PATH if path is None else Path(path)):
        try:
            cfg.update(read_json_file(p))
        except Exception:
            pass
    return cfg


def load_strict(path=None):
    """严格加载：example 默认值 + 目标配置；目标 JSON 损坏必须报错，不能静默降级。"""
    cfg = {}
    if EXAMPLE_PATH.exists():
        cfg.update(read_json_file(EXAMPLE_PATH))
    p = CONFIG_PATH if path is None else Path(path)
    if p.exists():
        cfg.update(read_json_file(p))
    return cfg


def save_atomic(cfg, path=None):
    """原子写配置：tmp + os.replace；不改变现有 save() 的调用约定。"""
    import os
    import tempfile
    p = CONFIG_PATH if path is None else Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix='.tmp-', suffix='.json')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(json.dumps(cfg, ensure_ascii=False, indent=2))
        os.replace(tmp, p)
    finally:
        try:
            os.unlink(tmp)
        except Exception:
            pass
    return p


def save(cfg, path=None):
    return save_atomic(cfg, path)
