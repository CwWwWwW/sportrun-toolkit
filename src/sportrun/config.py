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


def save(cfg, path=None):
    p = CONFIG_PATH if path is None else Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
    return p
