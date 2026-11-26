from pathlib import Path
def patch(path, pairs):
    p = Path(path); s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s: print('WARN missing %s: %r' % (path, a[:60]))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8'); print('patched', path)

patch('src/sportrun/cli.py', [
 ('  sportrun web        [--port 8765]  # 本地网页版个人配置管理界面',
  '  sportrun web        [--port 8765]  # 本地网页版个人配置管理界面\n  sportrun doctor     # 兼容性体检（微信/WMPF/小程序更新后先跑这个）'),
 ("    elif cmd == 'web':\n        from . import webui as mod",
  "    elif cmd == 'web':\n        from . import webui as mod\n    elif cmd == 'doctor':\n        from . import doctor as mod"),
])

patch('README.md', [
 ('    # 状态 / 引导\n    sportrun status\n    sportrun guide',
  '    # 状态 / 引导\n    sportrun status\n    sportrun guide\n    sportrun doctor      # 微信/WMPF/小程序更新后先跑这个'),
 ('- **一键重建**：缺环境/缺 key/缺工具时 sportrun bootstrap 自动补齐，点击类动作交给用户',
  '- **兼容性体检**：sportrun doctor 检查微信版本/WMPF 运行时/偏移配置/小程序缓存/凭据/注册表/计划任务，更新后先跑它\n- **一键重建**：缺环境/缺 key/缺工具时 sportrun bootstrap 自动补齐，点击类动作交给用户'),
])

patch('docs/ARCHITECTURE.md', [
 ('    │   ├── opsec.py                 # 指纹一致性/防篡改审计链/痕迹清理/可见指纹报告',
  '    │   ├── opsec.py                 # 指纹一致性/防篡改审计链/痕迹清理/可见指纹报告\n    │   ├── doctor.py                # 兼容性体检（微信/WMPF/小程序/配置/任务）'),
])

patch('Makefile', [
 ('.PHONY: setup auto check api run morning verify privacy opsec bootstrap test lint docs tasks',
  '.PHONY: setup auto check api run morning verify privacy opsec doctor bootstrap test lint docs tasks'),
 ('opsec:\n\t$(PY) -m sportrun.cli opsec --check',
  'opsec:\n\t$(PY) -m sportrun.cli opsec --check\n\ndoctor:\n\t$(PY) -m sportrun.cli doctor'),
])
print('done')
