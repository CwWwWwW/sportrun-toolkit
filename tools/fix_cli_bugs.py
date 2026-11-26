from pathlib import Path

# 1) CLI: --version / -V
p = Path('src/sportrun/cli.py')
s = p.read_text(encoding='utf-8')
old = """    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ('-h', '--help', 'help'):
        print(USAGE)
        return 0
"""
new = """    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ('-h', '--help', 'help'):
        print(USAGE)
        return 0
    if argv and argv[0] in ('-V', '--version', 'version'):
        from . import __version__
        print('sportrun-toolkit %s' % __version__)
        return 0
"""
assert old in s, 'cli pattern not found'
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('cli version flag added')

# 2) morning: -h/--help and unknown args must not hang
p = Path('src/sportrun/morning.py')
s = p.read_text(encoding='utf-8')
old = """def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    mode = 'watch'
    if '--test' in args:
        mode = 'test'
    elif '--now' in args:
        mode = 'now'
"""
new = """MORNING_USAGE = '''晨跑混合流程用法:
  sportrun morning --watch    进入晨跑值守（默认；07:00 起自动尝试，需用户先刷卡）
  sportrun morning --test     只做一次 getRunLine + startRun 探测（不跑步）
  sportrun morning --now      立即尝试一次晨跑流程（仍受服务端时间窗限制）
  sportrun morning --help     显示本帮助
说明：晨跑必须用户本人在田径场入口刷校园卡，软件无法伪造刷卡记录。'''


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if any(a in ('-h', '--help', 'help') for a in args):
        print(MORNING_USAGE)
        return 0
    allowed = {'--watch', '--test', '--now'}
    unknown = [a for a in args if a not in allowed]
    if unknown:
        print('未知参数: %s' % ' '.join(unknown))
        print(MORNING_USAGE)
        return 2
    mode = 'watch'
    if '--test' in args:
        mode = 'test'
    elif '--now' in args:
        mode = 'now'
"""
assert old in s, 'morning pattern not found'
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('morning help/unknown handling added')
