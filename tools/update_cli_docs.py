from pathlib import Path
def patch(path, pairs):
    p = Path(path); s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s: print('WARN missing %s: %r' % (path, a[:50]))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8'); print('patched', path)

patch('docs/USAGE.md', [
 ('| 其他时间（含周末） | 自动等到下一个窗口再执行（Ctrl+C 可退出） |',
  '| 其他时间（距下个窗口 1 小时内） | 自动等待到窗口再执行（Ctrl+C 可退出） |\n| 其他时间（距下个窗口超过 1 小时） | 打印下个窗口时间后退出，不阻塞终端；要立刻值守请用 sportrun --wait |'),
 ('    sportrun --now              不等待，立即尝试当前窗口',
  '    sportrun --now              不等待，立即尝试当前窗口\n    sportrun --wait             窗口还远也开始值守等待（适合挂机）'),
])

patch('README.md', [
 ('    # 日常：一条命令自动判断窗口并执行（晨跑/健康跑/等待）\n    sportrun',
  '    # 日常：一条命令自动判断窗口并执行（晨跑/健康跑/等待）\n    sportrun\n    sportrun --wait   # 可选：窗口还远也值守等待（挂机）'),
])

patch('src/sportrun/cli.py', [
 ('    sportrun                          一键自动：按当前时间自动晨跑/健康跑/等待',
  '    sportrun                          一键自动：按当前时间自动晨跑/健康跑/等待（>1h 只提示）\n    sportrun --wait                   窗口还远也值守等待'),
])
print('docs/help updated')
