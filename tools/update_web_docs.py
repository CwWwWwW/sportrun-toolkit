from pathlib import Path
def patch(path, pairs):
    p = Path(path); s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s: print('WARN missing %s: %r' % (path, a[:50]))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8'); print('patched', path)

patch('docs/USAGE.md', [
 ('页面按分组列出所有可修改配置（账号/签名凭据/设备与环境/跑步默认/安全隐身/校区坐标），',
  '页面按分组**完整显示**所有配置（openid/userid/datakey/linekey/schoolkey 均不隐藏），'),
 ('支持直接编辑保存、套用机型档案、添加/切换多账号；敏感值只显示“已设置”，不回显完整内容。',
  '支持直接编辑保存、套用 10 个内置机型档案、添加/行内切换/删除多账号，并提供账号切换分步指南与最近切换记录。'),
])

patch('README.md', [
 ('- **一键重建**：缺环境/缺 key/缺工具时 sportrun bootstrap 自动补齐，点击类动作交给用户',
  '- **一键重建**：缺环境/缺 key/缺工具时 sportrun bootstrap 自动补齐，点击类动作交给用户\n- **网页管理**：sportrun web 本地页面完整显示并管理全部配置/账号，内置 10 个设备机型档案'),
])
print('done')
