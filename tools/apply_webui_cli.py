from pathlib import Path
def patch(path, pairs):
    p = Path(path); s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s: print('WARN missing %s: %r' % (path, a[:60]))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8'); print('patched', path)

patch('src/sportrun/cli.py', [
 ('  sportrun account    [show|list|set ..|use NAME|import FILE|delete NAME]  # 换账号',
  '  sportrun account    [show|list|set ..|use NAME|import FILE|delete NAME]  # 换账号\n  sportrun web        [--port 8765]  # 本地网页版个人配置管理界面'),
 ("    elif cmd == 'account':\n        from . import accounts as mod",
  "    elif cmd == 'account':\n        from . import accounts as mod\n    elif cmd == 'web':\n        from . import webui as mod"),
])

patch('docs/USAGE.md', [
 ('## 四点半、换账号（多测试账号）',
  '## 四点半、网页版配置管理界面\n\n    sportrun web                 打开 http://127.0.0.1:8765/（仅本机可访问）\n    sportrun web --port 9000 --no-browser\n\n页面按分组列出所有可修改配置（账号/签名凭据/设备与环境/跑步默认/安全隐身/校区坐标），\n支持直接编辑保存、套用机型档案、添加/切换多账号；敏感值只显示“已设置”，不回显完整内容。\n\n## 四点半、换账号（多测试账号）'),
])

patch('README.md', [
 ('    # 换账号 / 多账号管理',
  '    # 网页版个人配置管理界面（本地）\n    sportrun web\n\n    # 换账号 / 多账号管理'),
 ('| [使用引导](docs/USAGE.md) | 一键命令、首次配置、日常流程、排障 |',
  '| [使用引导](docs/USAGE.md) | 一键命令、首次配置、日常流程、网页配置界面、排障 |'),
])

patch('Makefile', [
 ('auto:\n\t$(PY) -m sportrun.cli',
  'web:\n\t$(PY) -m sportrun.cli web\n\nauto:\n\t$(PY) -m sportrun.cli'),
])
print('done')
