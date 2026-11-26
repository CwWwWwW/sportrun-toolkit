from pathlib import Path
def patch(path, pairs):
    p = Path(path); s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s: print('WARN missing %s: %r' % (path, a[:50]))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8'); print('patched', path)

patch('README.md', [
 ('## 快速开始\n\n    # 安装（可编辑模式）\n    python -m pip install -e ".[dev,tools]"\n\n    # 环境体检\n    sportrun run --check          # 时间窗/学期进度/跑道配置\n    sportrun api --smoke          # 34 个只读接口自检',
  '## 快速开始（日常只需一条命令）\n\n    # 安装（可编辑模式）\n    python -m pip install -e ".[dev,tools]"\n\n    # 首次：配置向导（只问校区/配速/里程，回车即默认）\n    sportrun init\n\n    # 日常：一条命令自动判断窗口并执行（晨跑/健康跑/等待）\n    sportrun\n\n    # 状态 / 引导\n    sportrun status\n    sportrun guide\n\n    # 进阶（可选，功能全部保留）\n    sportrun run --check          # 时间窗/学期进度/跑道配置\n    sportrun api --smoke          # 34 个只读接口自检'),
 ('| [隐私与痕迹](docs/PRIVACY_AND_TRACES.md) | 本机痕迹最小化、请求一致性、服务端不可消除痕迹说明 |',
  '| [使用引导](docs/USAGE.md) | 一键命令、首次配置、日常流程、排障 |\n| [隐私与痕迹](docs/PRIVACY_AND_TRACES.md) | 本机痕迹最小化、请求一致性、服务端不可消除痕迹说明 |'),
])

patch('docs/ARCHITECTURE.md', [
 ('    │   ├── cli.py                   # 统一命令行入口',
  '    │   ├── cli.py                   # 统一命令行入口（默认一键自动）\n    │   ├── autoflow.py              # 一键自动：窗口判断/等待/向导/状态/引导'),
 ('    │   ├── README_方案说明.md',
  '    │   ├── USAGE.md\n    │   ├── README_方案说明.md'),
])

patch('Makefile', [
 ('.PHONY: setup check api run morning verify privacy opsec bootstrap test lint docs tasks',
  '.PHONY: setup auto check api run morning verify privacy opsec bootstrap test lint docs tasks'),
 ('check:\n\t$(PY) -m sportrun.cli run --check',
  'auto:\n\t$(PY) -m sportrun.cli\n\ncheck:\n\t$(PY) -m sportrun.cli run --check'),
])
print('docs patched')
