from pathlib import Path

def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s:
            print('WARN missing in %s: %r' % (path, a[:90]))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8')
    print('patched', path)

# ---------- autoflow P0-1 + validation ----------
patch('src/sportrun/autoflow.py', [
    ("    km = float(opts.km if opts.km is not None else (cfg.get('km') or 1.52))",
     "    try:\n        km = float(opts.km if opts.km is not None else (cfg.get('km') or 1.52))\n    except (TypeError, ValueError):\n        print('里程配置无效（应为数字，>=1.5）: %r' % (opts.km if opts.km is not None else cfg.get('km')))\n        return 2\n    if not (1.5 <= km <= 10):\n        print('里程超出范围 1.5-10 km: %s' % km)\n        return 2"),
    ("        ok = R.do_run(campus, pace_s, km, dry_run=False, wait=(not opts.now))\n        rc = 0 if ok else 1",
     "        try:\n            ok = R.do_run(campus, pace_s, km, dry=False, wait=(not opts.now))\n        except Exception as e:\n            print('健康跑执行异常: %s' % e)\n            ok = False\n        rc = 0 if ok else 1"),
])
# km validation in init
s = Path('src/sportrun/autoflow.py').read_text(encoding='utf-8')
s = s.replace("    cfg['km'] = float(km)\n", "    try:\n        km_val = float(km)\n    except (TypeError, ValueError):\n        print('里程无效: %r' % (km,))\n        return 2\n    if not (1.5 <= km_val <= 10):\n        print('里程超出范围 1.5-10 km: %s' % km_val)\n        return 2\n    cfg['km'] = km_val\n", 1)
# EOF safe input in init
s = s.replace("        campus = input('校区 [默认 %s，可选 shangchuan/wenxiang]: ' % default_campus).strip() or default_campus",
              "        try:\n            campus = input('校区 [默认 %s，可选 shangchuan/wenxiang]: ' % default_campus).strip() or default_campus\n        except (EOFError, RuntimeError):\n            campus = default_campus", 1)
Path('src/sportrun/autoflow.py').write_text(s, encoding='utf-8')
print('autoflow init patched')

# ---------- bootstrap P0-2 extraction rename ----------
p = Path('src/sportrun/bootstrap.py')
s = p.read_text(encoding='utf-8')
old = """        with zipfile.ZipFile(zip_path) as z:
            z.extractall(WORK)
        try:
            zip_path.unlink()
        except Exception:
            pass
        log('WMPFDebugger 解压完成（已删除下载压缩包）')
"""
new = """        with zipfile.ZipFile(zip_path) as z:
            z.extractall(WORK)
        try:
            zip_path.unlink()
        except Exception:
            pass
        # codeload 按 commit 打包，解压目录为 WMPFDebugger-<sha>；统一重命名到固定路径
        found = _locate_wmpfdbg_extracted(WORK)
        if found is not None:
            if found != dbg:
                try:
                    if dbg.exists():
                        shutil.rmtree(dbg)
                    found.rename(dbg)
                    log('WMPFDebugger 解压目录已规范为: %s' % dbg)
                except Exception as e:
                    log('解压目录重命名失败: %s' % e)
        else:
            log('解压后未找到 WMPFDebugger-* 目录，请检查下载包')
        log('WMPFDebugger 解压完成（已删除下载压缩包）')
"""
assert old in s
s = s.replace(old, new)
# add helper before ensure_wmpfdebugger
helper = """def _locate_wmpfdbg_extracted(root):
    \"\"\"在 work/ 下寻找 WMPFDebugger-* 解压目录（codeload 按 commit 命名）。\"\"\"
    try:
        cands = [p for p in Path(root).glob('WMPFDebugger-*') if p.is_dir()]
    except Exception:
        return None
    cands.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return cands[0] if cands else None


def ensure_wmpfdebugger(node, do):"""
s = s.replace('def ensure_wmpfdebugger(node, do):', helper, 1)
# frozen guard for do
s = s.replace("    args = ap.parse_args(argv)\n    do = not args.check",
              "    args = ap.parse_args(argv)\n    do = not args.check\n    if do and _frozen():\n        log('绿色版不能执行环境重建/下载/安装（缺少源码与 Python 环境）。')\n        log('请使用源码版: pip install -e \".[tools]\"，然后运行 sportrun bootstrap')\n        return 2", 1)
p.write_text(s, encoding='utf-8')
print('bootstrap extraction/frozen patched')

# ---------- verify validation ----------
patch('src/sportrun/verify.py', [
    ("    snap = snapshot()", "    if args.baseline and args.compare:\n        print('--baseline 与 --compare 不能同时使用（先保存基线，次日再对比）')\n        return 2\n    if args.watch and args.watch < 5:\n        print('--watch 间隔至少 5 秒')\n        return 2\n    try:\n        snap = snapshot()\n    except Exception as e:\n        print('读取账号状态失败: %s' % e)\n        return 1"),
    ("    if args.compare and OUT.exists():", "    if args.compare and not OUT.exists():\n        print('没有基线文件 %s，请先运行 sportrun verify --baseline' % OUT)\n        return 1\n    if args.compare and OUT.exists():"),
    ("            if v > base_count or m > base_morning:", "            if v != base_count or m != base_morning:"),
    ("                OUT.write_text(json.dumps({'baseline': snap, 'after': s}, ensure_ascii=False, indent=1), encoding='utf-8')\n                return 0",
     "                OUT.write_text(json.dumps({'baseline': snap, 'after': s}, ensure_ascii=False, indent=1), encoding='utf-8')\n                return 0"),
])
# ensure main returns 0 at end
s = Path('src/sportrun/verify.py').read_text(encoding='utf-8')
s = s.replace("                OUT.write_text(json.dumps({'baseline': snap, 'after': s}, ensure_ascii=False, indent=1), encoding='utf-8')\n                return 0\n\n\nif __name__",
              "                OUT.write_text(json.dumps({'baseline': snap, 'after': s}, ensure_ascii=False, indent=1), encoding='utf-8')\n                return 0\n    return 0\n\n\nif __name__")
Path('src/sportrun/verify.py').write_text(s, encoding='utf-8')
print('verify patched')

# ---------- cli: restore sys.argv, friendly import ----------
p = Path('src/sportrun/cli.py')
s = p.read_text(encoding='utf-8')
old_start = s.index("    cmd = argv[0]\n")
old_end = s.index("if __name__ == '__main__':", old_start)
new_block = """    cmd = argv[0]
    rest = argv[1:]
    modules = {'api': 'api', 'run': 'runner', 'morning': 'morning', 'verify': 'verify',
               'bootstrap': 'bootstrap', 'keys': 'keys', 'creds': 'credentials',
               'account': 'accounts', 'web': 'webui', 'doctor': 'doctor',
               'privacy': 'privacy', 'opsec': 'opsec', 'trace': 'opsec'}
    if cmd not in modules:
        print('未知命令: %s\\n' % cmd + USAGE)
        return 2
    if cmd == 'trace':
        rest = ['--trace']
    import importlib
    try:
        mod = importlib.import_module('sportrun.' + modules[cmd])
    except Exception as e:
        print('命令加载失败（可能是依赖缺失）: %s' % e)
        return 3
    old_argv = sys.argv
    try:
        sys.argv = [cmd] + rest
        return mod.main() or 0
    except SystemExit as e:
        return int(e.code or 0)
    except Exception as e:
        print('命令执行异常: %s' % e)
        return 1
    finally:
        sys.argv = old_argv


"""
s = s[:old_start] + new_block + s[old_end:]
p.write_text(s, encoding='utf-8')
print('cli patched')

# ---------- runner WORK mkdir guard ----------
patch('src/sportrun/runner.py', [
    ("WORK.mkdir(parents=True, exist_ok=True)", "try:\n    WORK.mkdir(parents=True, exist_ok=True)\nexcept Exception:\n    pass"),
])
