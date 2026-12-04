from pathlib import Path

p = Path('tests/test_cli.py')
s = p.read_text(encoding='utf-8')
s = s.replace('from datetime import datetime', 'from datetime import datetime, timedelta')
old = "    far = datetime.now().replace(hour=8, minute=30, second=0, microsecond=0)"
new = "    far = (datetime.now() + timedelta(days=1)).replace(hour=8, minute=30, second=0, microsecond=0)"
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('test_cli fixed')

p = Path('tests/test_health_fixes.py')
s = p.read_text(encoding='utf-8')
s = s.replace('import json\n\n', '')
p.write_text(s, encoding='utf-8')
print('test import fixed')

p = Path('健康跑实测结论.md')
s = p.read_text(encoding='utf-8')
old = """## 对程序代码的待修项（尚未提交，等确认）"""
new = """## 已修复并提交到仓库"""
assert old in s
s = s.replace(old, new)
s = s.replace('- runner.start_run：runSimilarity 改 0；', '- runner.start_run：runSimilarity 改为数字 0（修复服务端 500）；')
s = s.replace('- 时长解析：minTime/maxTime 按分钟换算；', '- 时长解析：新增 plan_duration()，按分钟换算并约束在 3–8 分钟/km 与 min/max 窗口内；')
s = s.replace('- runner.stop_run：openid 改为运行时通过 WMPFDebugger CDP 获取的 wx.login code；', '- runner.stop_run：openid 改为运行时通过 WMPFDebugger CDP 获取的 wx.login code（无 code 返回 NO_CODE，不误提交）；')
s = s.replace('- 启动前处理 000012：先查 getRunLine 拿到 detailId，用 code 调 stopRun 清残留；', '- 启动前处理 000012：getRunLine/startRun 遇到即用 code 调 stopRun 清残留后重试；')
p.write_text(s, encoding='utf-8')
print('doc updated')
