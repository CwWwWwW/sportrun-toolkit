#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建 Windows 绿色发布包：sportrun.exe + 运行时数据 + 文档 + 校验和。

用法: python tools/build_release.py [--skip-install]
产出: dist/sportrun-win-x64-v<version>.zip（含版本顶层目录）
"""
import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist'


def read_version():
    init = (ROOT / 'src' / 'sportrun' / '__init__.py').read_text(encoding='utf-8')
    m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', init)
    if not m:
        raise SystemExit('无法读取 __version__')
    return m.group(1)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def run(cmd, **kw):
    print('+', ' '.join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def build_exe(skip_install=False):
    if not skip_install:
        run([sys.executable, '-m', 'pip', 'install', 'pyinstaller', '--disable-pip-version-check', '--quiet'])
    run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--console',
         '--name', 'sportrun', '--paths', str(ROOT / 'src'), '--collect-submodules', 'sportrun',
         '--collect-data', 'sportrun',
         '--hidden-import', 'pefile', '--hidden-import', 'capstone', '--hidden-import', 'socks',
         '--runtime-tmpdir', '.', str(ROOT / 'release_entry.py')], cwd=ROOT)


def assemble(version):
    folder = 'sportrun-win-x64-v%s' % version
    rel = DIST / folder
    if rel.exists():
        shutil.rmtree(rel)
    (rel / 'config').mkdir(parents=True)
    (rel / 'data').mkdir()
    (rel / 'tools').mkdir()
    (rel / 'scripts').mkdir()
    (rel / 'docs').mkdir()

    shutil.copy2(DIST / 'sportrun.exe', rel / 'sportrun.exe')
    shutil.copy2(ROOT / 'config' / 'sportrun.example.json', rel / 'config' / 'sportrun.example.json')
    template = ROOT / 'config' / 'trajectory_template.json'
    if template.exists():
        shutil.copy2(template, rel / 'config' / 'trajectory_template.json')
    ssh_example = ROOT / 'config' / 'ssh_proxy.example.json'
    if ssh_example.exists():
        shutil.copy2(ssh_example, rel / 'config' / 'ssh_proxy.example.json')
    shutil.copy2(ROOT / 'data' / 'sportrun_endpoints.json', rel / 'data' / 'sportrun_endpoints.json')
    overrides = ROOT / 'data' / 'device_catalog' / 'form_factor_overrides.json'
    if overrides.exists():
        shutil.copy2(overrides, rel / 'data' / 'DEVICE_CATALOG_FORM_FACTOR_OVERRIDES.json')
    for name in ('cdp_wxlogin.js', 'WMPFDEBUGGER_PIN.json', 'flue_universal.py',
                 'dump_endpoints.py', 'extract_api_spec.py', 'build_registry.py', 'gen_api_doc.py',
                 'ssh_socks_proxy.py'):
        shutil.copy2(ROOT / 'tools' / name, rel / 'tools' / name)
    # 绿色版脚本直接调用 sportrun.exe，不依赖源码 Python
    shutil.copy2(ROOT / 'scripts' / 'sportrun.cmd', rel / 'sportrun.cmd')
    for target, source in (
            ('run_health.cmd', 'frozen_run_health.cmd'),
            ('run_morning.cmd', 'frozen_run_morning.cmd'),
            ('purge.ps1', 'frozen_purge.ps1'),
            ('uninstall.ps1', 'frozen_uninstall.ps1')):
        shutil.copy2(ROOT / 'scripts' / source, rel / 'scripts' / target)
    install_tasks = ROOT / 'scripts' / 'install_tasks.ps1'
    if install_tasks.exists():
        shutil.copy2(install_tasks, rel / 'scripts' / 'install_tasks.ps1')
    package_docs = ('README.md', 'USAGE.md', 'CLI.md', '部署指南.md', '数据库.md', 'ACCOUNT_ARCHITECTURE.md',
                    'ARCHITECTURE.md', 'CLASH_VERGE_PROXY.md',
                    '接口清单.md', 'SERVER_VISIBLE.md', 'PRIVACY_AND_TRACES.md',
                    'OPSEC_MATRIX.md', '安全测试报告.md', '已知剩余风险与待办.md',
                    '程序依赖与已知问题清单.md')
    for doc in package_docs:
        src = ROOT / 'docs' / doc
        if src.exists():
            shutil.copy2(src, rel / 'docs' / doc)
    for doc in ('健康跑实测结论.md', '晨跑实测结论.md'):
        src = ROOT / doc
        if src.exists():
            shutil.copy2(src, rel / doc)
    for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md'):
        src = ROOT / name
        if src.exists():
            shutil.copy2(src, rel / name)
    catalog_sources = ROOT / 'src' / 'sportrun' / 'device_catalog' / 'SOURCES.md'
    if catalog_sources.exists():
        shutil.copy2(catalog_sources, rel / 'DEVICE_CATALOG_SOURCES.md')
    catalog_license = ROOT / 'src' / 'sportrun' / 'device_catalog' / 'MOBILEMODELS-LICENSE.txt'
    if catalog_license.exists():
        (rel / 'LICENSES').mkdir(parents=True, exist_ok=True)
        shutil.copy2(catalog_license, rel / 'LICENSES' / 'MobileModels-CC-BY-NC-SA-4.0.txt')
    readme_text = (ROOT / 'release_readme.txt').read_text(encoding='utf-8')
    (rel / 'README.txt').write_text('版本: v%s\n\n%s' % (version, readme_text), encoding='utf-8')

    files = sorted(p for p in rel.rglob('*') if p.is_file())
    lines = ['%s  %s' % (sha256(p), p.relative_to(rel).as_posix()) for p in files]
    (rel / 'SHA256SUMS.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return rel


def make_zip(rel):
    zpath = DIST / (rel.name + '.zip')
    if zpath.exists():
        zpath.unlink()
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in sorted(rel.rglob('*')):
            if p.is_file():
                z.write(p, (rel.name + '/' + p.relative_to(rel).as_posix()))
    return zpath


def verify(rel, zpath):
    required = ['sportrun.exe', 'sportrun.cmd', 'config/sportrun.example.json',
                'config/trajectory_template.json', 'data/sportrun_endpoints.json',
                'data/DEVICE_CATALOG_FORM_FACTOR_OVERRIDES.json',
                'tools/cdp_wxlogin.js', 'tools/WMPFDEBUGGER_PIN.json',
                'scripts/run_health.cmd', 'scripts/run_morning.cmd', 'scripts/install_tasks.ps1',
                'docs/README.md', 'docs/CLI.md', 'docs/部署指南.md', 'docs/USAGE.md', 'docs/数据库.md',
                'docs/ACCOUNT_ARCHITECTURE.md',
                'docs/CLASH_VERGE_PROXY.md',
                'README.txt', 'SHA256SUMS.txt', 'LICENSE',
                'THIRD_PARTY_NOTICES.md', 'DEVICE_CATALOG_SOURCES.md']
    required.append('LICENSES/MobileModels-CC-BY-NC-SA-4.0.txt')
    missing = [r for r in required if not (rel / r).exists()]
    if missing:
        raise SystemExit('发布目录缺少: %s' % ', '.join(missing))
    with zipfile.ZipFile(zpath) as z:
        bad = z.testzip()
        if bad:
            raise SystemExit('zip 损坏: %s' % bad)
        names = set(z.namelist())
    for r in required:
        if '%s/%s' % (rel.name, r) not in names:
            raise SystemExit('zip 缺少: %s' % r)
    for p in rel.rglob('*'):
        if p.suffix.lower() in ('.py', '.js', '.json', '.txt', '.cmd', '.ps1', '.md') and p.is_file():
            try:
                text = p.read_text(encoding='utf-8', errors='ignore')
            except Exception:
                continue
            for bad in ('C:/Users/', 'C:\\Users\\', 'E:\\python'):
                if bad in text:
                    raise SystemExit('发布包含开发机绝对路径 %s: %s' % (bad, p))
    print('发布校验通过:', zpath)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--skip-build', action='store_true', help='复用现有 dist/sportrun.exe')
    ap.add_argument('--skip-install', action='store_true', help='不重新安装 pyinstaller')
    args = ap.parse_args(argv)
    DIST.mkdir(exist_ok=True)
    version = read_version()
    pyproject = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
    if ('version = "%s"' % version) not in pyproject:
        raise SystemExit('版本不一致：__init__=%s，pyproject 未同步' % version)
    notes = (ROOT / 'release_notes.md').read_text(encoding='utf-8')
    m = re.search(r'^## SportRun Toolkit v([0-9.]+)', notes, re.M)
    if not m or m.group(1) != version:
        raise SystemExit('版本不一致：__init__=%s，release_notes 最新版本=%s'
                         % (version, m.group(1) if m else '(缺失)'))
    print('版本:', version)
    if not args.skip_build:
        build_exe(skip_install=args.skip_install)
    rel = assemble(version)
    zpath = make_zip(rel)
    verify(rel, zpath)
    print('产物:', zpath)
    print('SHA256:', sha256(zpath))
    return 0


if __name__ == '__main__':
    sys.exit(main())
