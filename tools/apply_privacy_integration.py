from pathlib import Path

def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding='utf-8')
    for old, new in pairs:
        if old not in s:
            print('WARN missing %s: %r' % (path, old[:70]))
        s = s.replace(old, new)
    p.write_text(s, encoding='utf-8')
    print('patched', path)

# cli.py
patch('src/sportrun/cli.py', [
 ("  sportrun creds      # 通过 WMPFDebugger CDP 重新获取 openid/userid\n\"\"\"",
  "  sportrun creds      # 通过 WMPFDebugger CDP 重新获取 openid/userid\n  sportrun privacy    [--check|--harden|--scrub|--clipboard]  # 本地痕迹最小化/配置加固\n\"\"\""),
 ("    elif cmd == 'creds':\n        from . import credentials as mod",
  "    elif cmd == 'creds':\n        from . import credentials as mod\n    elif cmd == 'privacy':\n        from . import privacy as mod"),
])

# runner.py
patch('src/sportrun/runner.py', [
 ("import argparse, hashlib, json, os, random, sys, time\nfrom datetime import datetime, date\nfrom pathlib import Path\n\nimport requests",
  "import argparse, hashlib, json, os, random, sys, time\nfrom datetime import datetime, date\nfrom pathlib import Path\n\nimport requests\n\nfrom . import privacy"),
 ("def log(msg):\n    line = '%s %s' % (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), msg)",
  "def log(msg):\n    line = privacy.mask_text('%s %s' % (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), msg))\n    privacy.rotate_log(LOG)"),
 ("    print('SportRun 账号:', OPENID, USERID)",
  "    print('SportRun 账号:', privacy.mask_text(OPENID), privacy.mask_text(USERID))"),
])

# api.py
patch('src/sportrun/api.py', [
 ("import requests\n\nBASE_DIR", "import requests\n\nfrom . import privacy\n\nBASE_DIR"),
 ("    ap.add_argument('--run-file', help='批量实验数据 JSON')",
  "    ap.add_argument('--run-file', help='批量实验数据 JSON')\n    ap.add_argument('--no-redact', action='store_true', help='输出不脱敏（默认对 openid/userid/sign 等脱敏）')"),
 ("        print(json.dumps(api.invoke(args.invoke, params, sign_fields_override=fields,\n                                    sign_key_override=args.sign_key or None), ensure_ascii=False))",
  "        r = api.invoke(args.invoke, params, sign_fields_override=fields,\n                       sign_key_override=args.sign_key or None)\n        print(json.dumps(r, ensure_ascii=False) if args.no_redact else privacy.redact_json(r))"),
 ("        print(json.dumps(api.request(args.call, data=params, method=args.method), ensure_ascii=False))",
  "        r = api.request(args.call, data=params, method=args.method)\n        print(json.dumps(r, ensure_ascii=False) if args.no_redact else privacy.redact_json(r))"),
 ("            print(json.dumps(results[-1], ensure_ascii=False)[:600])",
  "            print(json.dumps(results[-1], ensure_ascii=False)[:600] if args.no_redact else privacy.redact_json(results[-1])[:600])"),
 ("        (BASE_DIR / 'api_run_result.json').write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding='utf-8')",
  "        out = results if args.no_redact else privacy.redact_obj(results)\n        (BASE_DIR / 'work' / 'api_run_result.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')"),
])

# keys.py
patch('src/sportrun/keys.py', [
 ("ROOT = Path(__file__).resolve().parents[2]\nfrom . import srlib  # noqa",
  "ROOT = Path(__file__).resolve().parents[2]\nfrom . import srlib  # noqa\nfrom . import privacy"),
 ("    print('收集到的硬编码 32 位 key:', sorted(all_keys))",
  "    print('收集到的硬编码 32 位 key:', [privacy.mask_text(k) for k in sorted(all_keys)])"),
 ("            print('%s: %s -> %s' % (k, cfg.get(k), v))",
  "            print('%s: %s -> %s' % (k, privacy.mask_text(str(cfg.get(k))), privacy.mask_text(str(v))))"),
])

# credentials.py
patch('src/sportrun/credentials.py', [
 ("ROOT = Path(__file__).resolve().parents[2]\nfrom . import runner as A",
  "ROOT = Path(__file__).resolve().parents[2]\nfrom . import runner as A\nfrom . import privacy"),
 ("    print('authLogin =>', json.dumps(data, ensure_ascii=False)[:600])",
  "    print('authLogin =>', privacy.redact_json(data)[:600])"),
 ("    print('openid/userid:', old, '->', (cfg['openid'], cfg['userid']))",
  "    print('openid/userid:', privacy.mask_text(str(old)), '->', privacy.mask_text(str((cfg['openid'], cfg['userid']))))\n    print(privacy.clear_clipboard())"),
])
print('integration done')
