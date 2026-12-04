"""Node.js 解析：PATH 或 bootstrap 下载的便携版（work/node-v*-win-x64/node.exe）。"""
import shutil
import subprocess

from .paths import ROOT


def node_version(path):
    try:
        out = subprocess.run([str(path), '--version'], capture_output=True, text=True,
                             errors='replace', timeout=20).stdout.strip()
        major = out.lstrip('v').split('.')[0]
        return int(major) if major.isdigit() else 0
    except Exception:
        return 0


def resolve_node(min_major=22):
    candidates = []
    p = shutil.which('node')
    if p:
        candidates.append(p)
    work = ROOT / 'work'
    if work.exists():
        for exe in sorted(work.glob('node-v*-win-x64/node.exe')):
            candidates.append(str(exe))
    for cand in candidates:
        if cand and node_version(cand) >= min_major:
            return cand
    return None
