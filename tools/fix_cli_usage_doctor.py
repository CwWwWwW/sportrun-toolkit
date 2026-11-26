from pathlib import Path
p = Path('src/sportrun/cli.py')
s = p.read_text(encoding='utf-8')
old = '  sportrun account    [show|list|set --openid .. --userid ..|use NAME|import FILE|delete NAME]  # 换账号'
new = old + '\n  sportrun web        [--port 8765]  # 本地网页版个人配置/账号管理界面\n  sportrun doctor     # 兼容性体检（微信/WMPF/小程序更新后先跑这个）'
assert old in s
s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8')
print('usage updated')

p = Path('src/sportrun/doctor.py')
s = p.read_text(encoding='utf-8')
s = s.replace('import json, os, platform, shutil, subprocess, sys', 'import json, os, shutil, subprocess, sys')
p.write_text(s, encoding='utf-8')
print('doctor import fixed')
