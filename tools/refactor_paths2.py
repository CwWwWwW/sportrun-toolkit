from pathlib import Path
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')
idx = s.index("if __name__ == '__main__':")
new = '''def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--run', action='store_true')
    ap.add_argument('--auto', action='store_true')
    ap.add_argument('--campus', default='shangchuan', choices=list(CAMPUS.keys()))
    ap.add_argument('--pace', default='6:00', help='min/km, 例如 6:00')
    ap.add_argument('--km', type=float, default=1.52)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args(argv)
    try:
        mm, ss = args.pace.split(':')
        pace_s = int(mm) * 60 + int(ss)
    except Exception:
        pace_s = 360
    if args.check or not (args.run or args.auto):
        cmd_check(args.campus)
        return 0
    if args.run:
        return 0 if do_run(args.campus, pace_s, args.km, args.dry_run, wait=False) else 1
    if args.auto:
        return 0 if do_run(args.campus, pace_s, args.km, args.dry_run, wait=True) else 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
'''
p.write_text(s[:idx] + new, encoding='utf-8')
print('runner main refactored')

# patch tools data paths
def rep(path, pairs):
    p = Path(path); s = p.read_text(encoding='utf-8')
    for a,b in pairs: s = s.replace(a,b)
    p.write_text(s, encoding='utf-8'); print('patched', path)

rep('tools/dump_endpoints.py', [("Path('api_endpoints.json')", "Path('data/api_endpoints.json')")])
rep('tools/extract_api_spec.py', [("Path('api_spec_raw.json')", "Path('data/api_spec_raw.json')")])
rep('tools/build_registry.py', [
 ("Path('api_endpoints.json')", "Path('data/api_endpoints.json')"),
 ("Path('api_spec_raw.json')", "Path('data/api_spec_raw.json')"),
 ("Path('api_probe_result.json')", "Path('data/api_probe_result.json')"),
 ("Path('sportrun_endpoints.json')", "Path('data/sportrun_endpoints.json')"),
])
rep('tools/gen_api_doc.py', [
 ("Path('sportrun_endpoints.json')", "Path('data/sportrun_endpoints.json')"),
 ("Path('接口清单.md')", "Path('docs/接口清单.md')"),
])
for f in ('tools/probe_endpoints.py', 'tools/probe_readonly2.py', 'tools/probe_readonly3.py'):
    try:
        rep(f, [("api_probe_result.json", "data/api_probe_result.json")])
    except FileNotFoundError:
        pass
print('tools patched')
