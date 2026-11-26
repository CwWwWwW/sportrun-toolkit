from pathlib import Path

# 1) trace alias fix
p = Path('src/sportrun/cli.py')
s = p.read_text(encoding='utf-8')
s = s.replace("""    elif cmd == 'opsec' or cmd == 'trace':
        from . import opsec as mod
    else:""", """    elif cmd == 'opsec':
        from . import opsec as mod
    elif cmd == 'trace':
        from . import opsec as mod
        rest = ['--trace']
    else:""")
p.write_text(s, encoding='utf-8')
print('trace alias fixed')

# 2) autoflow: no unbounded hang; --wait explicit
p = Path('src/sportrun/autoflow.py')
s = p.read_text(encoding='utf-8')
old = """    kind, start = state
    if kind.startswith('wait_') and not opts.now:
        print('等待到 %s ...' % start.strftime('%Y-%m-%d %H:%M'))
        try:
            wait_until(start)
        except KeyboardInterrupt:
            print('已取消等待。')
            return 130
        kind, start = window_state()
"""
new = """    kind, start = state
    if kind.startswith('wait_') and not opts.now:
        remain = (start - datetime.now()).total_seconds()
        if not (opts.wait or remain <= 3600):
            print('下个窗口: %s（约 %.1f 小时后）' % (start.strftime('%m-%d %H:%M'), remain / 3600.0))
            print('查看状态: sportrun status')
            print('立即开始值守等待: sportrun --wait')
            print('日常全自动: 由计划任务在窗口前自动启动（06:58 / 09:05）')
            return 0
        print('等待到 %s ...（Ctrl+C 可退出）' % start.strftime('%Y-%m-%d %H:%M'))
        try:
            wait_until(start)
        except KeyboardInterrupt:
            print('已取消等待。')
            return 130
        kind, start = window_state()
"""
assert old in s, 'autoflow wait block not found'
s = s.replace(old, new)
s = s.replace("    ap.add_argument('--now', action='store_true', help='不等待，立即尝试当前窗口')",
              "    ap.add_argument('--now', action='store_true', help='不等待，立即尝试当前窗口')\n    ap.add_argument('--wait', action='store_true', help='窗口还远也开始值守等待（默认只在 1 小时内自动等待）')")
p.write_text(s, encoding='utf-8')
print('autoflow wait behavior fixed')
