from pathlib import Path
# bootstrap final message + module names
p = Path('src/sportrun/bootstrap.py')
s = p.read_text(encoding='utf-8')
s = s.replace("log('全部完成。可以运行: python sportrun_auto.py --check / --run --campus shangchuan')",
              "log('全部完成。可以运行: sportrun run --check / sportrun run --run --campus shangchuan')")
p.write_text(s, encoding='utf-8')

# docs command/path replacements
repl = [
 ('python sportrun_auto.py --check', 'sportrun run --check'),
 ('python sportrun_auto.py --run', 'sportrun run --run'),
 ('python sportrun_auto.py --auto', 'sportrun run --auto'),
 ('python sportrun_auto.py', 'sportrun run'),
 ('python sportrun_api.py --smoke', 'sportrun api --smoke'),
 ('python sportrun_api.py --registry', 'sportrun api --registry'),
 ('python sportrun_api.py --invoke', 'sportrun api --invoke'),
 ('python sportrun_api.py --call', 'sportrun api --call'),
 ('python sportrun_api.py --run-file', 'sportrun api --run-file'),
 ('python sportrun_morning.py --watch', 'sportrun morning --watch'),
 ('python sportrun_morning.py --test', 'sportrun morning --test'),
 ('python sportrun_morning.py --now', 'sportrun morning --now'),
 ('python sportrun_morning.py', 'sportrun morning'),
 ('python sportrun_verify.py', 'sportrun verify'),
 ('python bootstrap.py', 'sportrun bootstrap'),
 ('python tools/refresh_keys.py', 'sportrun keys'),
 ('python tools/refresh_credentials.py', 'sportrun creds'),
 ('run_sportrun_morning.cmd', 'scripts/run_morning.cmd'),
 ('run_sportrun.cmd', 'scripts/run_health.cmd'),
 ('sportrun_config.json', 'config/sportrun.json'),
 ('sportrun_endpoints.json', 'data/sportrun_endpoints.json'),
 ('api_endpoints.json', 'data/api_endpoints.json'),
 ('README_一键重建.md', 'docs/README_一键重建.md'),
]
for f in Path('docs').glob('*.md'):
    s = f.read_text(encoding='utf-8')
    for a, b in repl:
        s = s.replace(a, b)
    f.write_text(s, encoding='utf-8')
    print('updated', f.name)
