from pathlib import Path
def patch(path, pairs):
    p = Path(path); s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s: print('WARN missing %s: %r' % (path, a[:50]))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8'); print('patched', path)

patch('README.md', [
 ('| [隐私与痕迹](docs/PRIVACY_AND_TRACES.md) | 本机痕迹最小化、请求一致性、服务端不可消除痕迹说明 |',
  '| [隐私与痕迹](docs/PRIVACY_AND_TRACES.md) | 本机痕迹最小化、请求一致性、服务端不可消除痕迹说明 |\n| [OPSEC 矩阵](docs/OPSEC_MATRIX.md) | 每个阶段的痕迹清单、处置方式、不可消除项 |'),
 ('    # 本地隐私/痕迹检查与加固\n    sportrun privacy --check\n    sportrun privacy --harden\n    sportrun privacy --scrub',
  '    # 本地隐私/痕迹检查与加固\n    sportrun privacy --check\n    sportrun privacy --harden\n    sportrun privacy --scrub\n\n    # 设备指纹一致性 / 审计链 / 可见指纹报告 / 痕迹清理\n    sportrun opsec --check\n    sportrun opsec --fix-profile\n    sportrun opsec --audit-verify\n    sportrun opsec --trace\n    sportrun opsec --purge --remove-tasks'),
])

patch('SECURITY.md', [
 ('- 本地痕迹最小化：sportrun privacy --check/--harden/--scrub/--clipboard，详见 docs/PRIVACY_AND_TRACES.md。',
  '- 本地痕迹最小化：sportrun privacy --check/--harden/--scrub/--clipboard，详见 docs/PRIVACY_AND_TRACES.md。\n- OPSEC：sportrun opsec --check/--fix-profile/--audit-verify/--trace/--purge，详见 docs/OPSEC_MATRIX.md。\n- 防篡改审计链：work/audit.jsonl 为 hash 链，opsec --audit-verify 可验证测试记录未被篡改。\n- 一键卸载清理：scripts/uninstall.ps1（删计划任务 + work/）。'),
])

patch('docs/ARCHITECTURE.md', [
 ('    │   ├── privacy.py               # 本地痕迹最小化/日志脱敏/配置 ACL 加固',
  '    │   ├── privacy.py               # 本地痕迹最小化/日志脱敏/配置 ACL 加固\n    │   ├── opsec.py                 # 指纹一致性/防篡改审计链/痕迹清理/可见指纹报告'),
 ('    │   ├── PRIVACY_AND_TRACES.md',
  '    │   ├── PRIVACY_AND_TRACES.md\n    │   ├── OPSEC_MATRIX.md'),
 ('| privacy.py | 脱敏/日志轮转/ACL/剪贴板清理 | 标准库 |',
  '| privacy.py | 脱敏/日志轮转/ACL/剪贴板清理 | 标准库 |\n| opsec.py | 设备指纹一致性校验、审计链、purge、trace 报告 | 标准库 |'),
])

patch('Makefile', [
 ('.PHONY: setup check api run morning verify privacy bootstrap test lint docs tasks',
  '.PHONY: setup check api run morning verify privacy opsec bootstrap test lint docs tasks'),
 ('privacy:\n\t$(PY) -m sportrun.cli privacy --check',
  'privacy:\n\t$(PY) -m sportrun.cli privacy --check\n\nopsec:\n\t$(PY) -m sportrun.cli opsec --check'),
])
print('docs patched')
