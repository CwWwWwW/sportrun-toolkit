from pathlib import Path

p = Path('src/sportrun/cli.py')
s = p.read_text(encoding='utf-8')
start = s.index('USAGE = ' + chr(34)*3)
end = s.index(chr(34)*3, start + 10) + 3
new_usage = 'USAGE = ' + chr(34)*3 + '''sportrun CLI

日常（推荐，日常只需要第一条）:
  sportrun                          一键自动：按当前时间自动晨跑/健康跑/等待
  sportrun init                     首次配置向导（只问 1-2 个问题）
  sportrun status                   查看当前窗口/账号进度/审计链状态
  sportrun guide                    完整使用引导

高级（一般不用，全部保留）:
  sportrun auto                    显式自动模式（可带 --dry-run/--now/--campus 等）
  sportrun api        [--smoke|--registry|--invoke NAME|--call PATH|--run-file FILE]
  sportrun run        [--check|--run|--auto] [--campus shangchuan|wenxiang] [...]
  sportrun morning    [--watch|--test|--now]
  sportrun verify     [--baseline|--compare|--watch SEC]
  sportrun bootstrap  [--check] [--skip-credentials]
  sportrun keys       # 从本机小程序缓存重新提取 datakey/linekey/schoolkey
  sportrun creds      # 通过 WMPFDebugger CDP 重新获取 openid/userid
  sportrun privacy    [--check|--harden|--scrub|--clipboard]  # 本机痕迹最小化
  sportrun opsec      [--check|--fix-profile|--audit-verify|--purge|--trace]  # 指纹/审计/清理
''' + chr(34)*3
s = s[:start] + new_usage + s[end:]

old_dispatch = '''    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(USAGE)
        return 0
    cmd = argv[0]
    rest = argv[1:]
'''
new_dispatch = '''    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ('-h', '--help', 'help'):
        print(USAGE)
        return 0
    if not argv or argv[0].startswith('-'):
        from . import autoflow as auto
        return auto.main(['auto'] + argv) or 0
    if argv[0] in ('auto', 'init', 'status', 'guide'):
        from . import autoflow as auto
        return auto.main(argv) or 0
    cmd = argv[0]
    rest = argv[1:]
'''
assert old_dispatch in s, 'dispatch pattern missing'
s = s.replace(old_dispatch, new_dispatch)
p.write_text(s, encoding='utf-8')
print('cli patched')

# config defaults
import json
for path in ('config/sportrun.json', 'config/sportrun.example.json'):
    q = Path(path)
    data = json.loads(q.read_text(encoding='utf-8'))
    data.setdefault('campus_default', 'shangchuan')
    data.setdefault('pace', '6:00')
    data.setdefault('km', 1.52)
    data.setdefault('stealth', True)
    q.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print('config updated', path)
