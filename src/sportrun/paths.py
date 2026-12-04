"""路径解析：源码运行 vs PyInstaller 打包 exe。"""
import sys
from pathlib import Path


def project_root():
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


ROOT = project_root()
