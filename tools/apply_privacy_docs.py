from pathlib import Path


def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s:
            print('WARN missing %s: %r' % (path, a[:60]))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8')
    print('patched', path)


patch('Makefile', [
 ('.PHONY: setup check api run morning verify bootstrap test lint docs tasks',
  '.PHONY: setup check api run morning verify privacy bootstrap test lint docs tasks'),
 ('bootstrap:\n\t$(PY) -m sportrun.cli bootstrap',
  'privacy:\n\t$(PY) -m sportrun.cli privacy --check\n\nbootstrap:\n\t$(PY) -m sportrun.cli bootstrap'),
])

patch('README.md', [
 ('| [实验数据模板](docs/实验数据模板.json) | 批量接口测试数据格式 |',
  '| [实验数据模板](docs/实验数据模板.json) | 批量接口测试数据格式 |\n| [隐私与痕迹](docs/PRIVACY_AND_TRACES.md) | 本机痕迹最小化、请求一致性、服务端不可消除痕迹说明 |'),
 ('    # 结果核对\n    sportrun verify --baseline\n    sportrun verify --compare',
  '    # 结果核对\n    sportrun verify --baseline\n    sportrun verify --compare\n\n    # 本地隐私/痕迹检查与加固\n    sportrun privacy --check\n    sportrun privacy --harden\n    sportrun privacy --scrub'),
])

patch('SECURITY.md', [
 ('- 测试范围仅限本人账号/授权测试环境，不读取他人数据、不做破坏性操作。',
  '- 测试范围仅限本人账号/授权测试环境，不读取他人数据、不做破坏性操作。\n- 本地痕迹最小化：sportrun privacy --check/--harden/--scrub/--clipboard，详见 docs/PRIVACY_AND_TRACES.md。\n- 服务端访问日志/跑步记录/刷卡记录等审计痕迹天然存在，客户端无法也不应尝试删除或混淆；安全改进应从服务端侧落实。'),
])

patch('docs/ARCHITECTURE.md', [
 ('    │   ├── verify.py                # 跑前/跑后结果核对、轮询检测有效次数',
  '    │   ├── verify.py                # 跑前/跑后结果核对、轮询检测有效次数\n    │   ├── privacy.py               # 本地痕迹最小化/日志脱敏/配置 ACL 加固'),
 ('    │   ├── 安全测试报告.md',
  '    │   ├── 安全测试报告.md\n    │   ├── PRIVACY_AND_TRACES.md'),
 ('| verify.py | 结果核对/基线/轮询 | requests |',
  '| verify.py | 结果核对/基线/轮询 | requests |\n| privacy.py | 脱敏/日志轮转/ACL/剪贴板清理 | 标准库 |'),
])

patch('src/sportrun/api.py', [
 ("        out = results if args.no_redact else privacy.redact_obj(results)\n        (BASE_DIR / 'work' / 'api_run_result.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')",
  "        out = results if args.no_redact else privacy.redact_obj(results)\n        (BASE_DIR / 'work').mkdir(parents=True, exist_ok=True)\n        (BASE_DIR / 'work' / 'api_run_result.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')"),
])
print('done')
