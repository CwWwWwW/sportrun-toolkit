from pathlib import Path
p = Path('bootstrap.py')
s = p.read_text(encoding='utf-8')
s = s.replace("""    if dbg and node:
        ok['debugger_started'] = start_debugger(dbg, node, do) is not None or port_open(62000)
""", """    if do and dbg and node:
        ok['debugger_started'] = start_debugger(dbg, node, True) is not None or port_open(62000)
    elif not do:
        ok['debugger_running'] = port_open(62000)
""")
s = s.replace("""    if all(v for v in ok.values() if v is not None):
        log('全部完成。可以运行: python sportrun_auto.py --check / --run --campus shangchuan')
        return 0
""", """    required = [k for k in ok.keys() if k != 'debugger_running']
    if all(ok[k] for k in required):
        log('全部完成。可以运行: python sportrun_auto.py --check / --run --campus shangchuan')
        return 0
""")
p.write_text(s, encoding='utf-8')
print('patched')
