from pathlib import Path
def patch(path, pairs):
    p = Path(path); s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s: print('WARN missing %s: %r' % (path, a[:50]))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8'); print('patched', path)

patch('src/sportrun/cli.py', [
 ("  sportrun opsec      [--check|--fix-profile|--audit-verify|--purge|--trace]  # 指纹/审计/清理",
  "  sportrun opsec      [--check|--fix-profile|--audit-verify|--purge|--trace]  # 指纹/审计/清理\n  sportrun account    [show|list|set --openid .. --userid ..|use NAME|import FILE|delete NAME]  # 换账号"),
 ("    elif cmd == 'creds':\n        from . import credentials as mod",
  "    elif cmd == 'creds':\n        from . import credentials as mod\n    elif cmd == 'account':\n        from . import accounts as mod"),
])

patch('docs/USAGE.md', [
 ('## 五、常见问题',
  '## 四点半、换账号（多测试账号）\n\n    sportrun account show                     查看当前账号（脱敏）\n    sportrun account list                     列出已保存账号\n    sportrun account set --openid 或 --userid --name 别名   保存并切换\n    sportrun account use 别名                 切换到已保存账号\n    sportrun account import accounts.json     批量导入\n    sportrun account delete 别名              删除\n\n换账号只影响本机 config/sportrun.json 的 openid/userid；请只使用本人有权限的测试账号。\n自动获取当前微信账号：sportrun creds\n\n## 五、常见问题'),
])

patch('README.md', [
 ('    # 本地隐私/痕迹检查与加固',
  '    # 换账号 / 多账号管理\n    sportrun account show\n    sportrun account set --openid ... --userid ... --name test-a\n\n    # 本地隐私/痕迹检查与加固'),
])
print('docs patched')
