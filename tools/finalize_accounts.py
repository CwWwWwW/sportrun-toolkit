from pathlib import Path
p = Path('.gitignore')
s = p.read_text(encoding='utf-8')
if 'config/accounts.json' not in s:
    s = s.replace('# 注意：config/sportrun.json 内含测试账号', '# 多账号保存文件（可能含多个测试账号凭据，默认不进仓库）\nconfig/accounts.json\n\n# 注意：config/sportrun.json 内含测试账号')
    p.write_text(s, encoding='utf-8')
print('gitignore updated')

p = Path('docs/USAGE.md')
s = p.read_text(encoding='utf-8')
s = s.replace('换账号只影响本机 config/sportrun.json 的 openid/userid；请只使用本人有权限的测试账号。',
              '换账号只影响本机 config/sportrun.json 的 openid/userid；多账号列表保存在 config/accounts.json（已 gitignore，不上传）；请只使用本人有权限的测试账号。')
p.write_text(s, encoding='utf-8')
print('usage updated')
