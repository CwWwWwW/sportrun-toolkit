from pathlib import Path

p = Path('src/sportrun/opsec.py')
s = p.read_text(encoding='utf-8')
start = s.index('    tasks = []')
end = s.index("    report['local_traces'].append({'scheduled_tasks': tasks})")
new = ("    tasks = []\n"
       "    try:\n"
       "        r = subprocess.run(['schtasks', '/Query', '/FO', 'CSV', '/NH'], capture_output=True, text=True, timeout=30)\n"
       "        import csv, io\n"
       "        for row in csv.reader(io.StringIO(r.stdout or '')):\n"
       "            if row and 'SportRunAuto' in str(row[0]):\n"
       "                tasks.append(str(row[0]))\n"
       "    except Exception:\n"
       "        pass\n")
s = s[:start] + new + s[end:]
p.write_text(s, encoding='utf-8')
print('opsec trace parsing fixed')

# CLI: add opsec / trace subcommands
p = Path('src/sportrun/cli.py')
s = p.read_text(encoding='utf-8')
s = s.replace("  sportrun privacy    [--check|--harden|--scrub|--clipboard]  # 本地痕迹最小化/配置加固\n\"\"\"",
              "  sportrun privacy    [--check|--harden|--scrub|--clipboard]  # 本地痕迹最小化/配置加固\n  sportrun opsec      [--check|--fix-profile|--audit-verify|--purge|--trace]  # 指纹一致性/审计链/痕迹清理\n\"\"\"")
s = s.replace("    elif cmd == 'privacy':\n        from . import privacy as mod",
              "    elif cmd == 'privacy':\n        from . import privacy as mod\n    elif cmd == 'opsec' or cmd == 'trace':\n        from . import opsec as mod")
p.write_text(s, encoding='utf-8')
print('cli patched')

# runner: audit events on run completion
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')
s = s.replace("from . import privacy", "from . import privacy\nfrom . import opsec")
marker = "    print('=' * 60)"
idx = s.index(marker)
s = s[:idx] + ("    try:\n"
               "        opsec.audit_event('check', {'campus': campus, 'runScore': _H.get('runScore'), 'retcode': _H.get('retcode')})\n"
               "    except Exception:\n"
               "        pass\n") + s[idx:]
p.write_text(s, encoding='utf-8')
print('runner audit hook patched')
