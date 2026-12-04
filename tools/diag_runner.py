from pathlib import Path
s = Path('src/sportrun/runner.py').read_text(encoding='utf-8')
checks = {
 'reload': "def load_state():\n    try:\n        return json.loads(STATE.read_text(encoding='utf-8'))",
 'log': "def log(msg):\n    line = privacy.mask_text",
 'personal': "def get_personal():\n    r = _request('POST', API + '/f/api/getPersonaldata",
 'plan': "def plan_duration(pace_s_per_km, target_km, min_time, max_time, mileage_target):",
 'wxlogin': "    script = ROOT / 'tools' / 'cdp_wxlogin.js'\n    try:\n        proc = subprocess.run(['node', str(script)]",
}
for k, v in checks.items():
    print(k, v in s)
# show wxlogin block repr
i = s.find('def get_wxlogin_code')
print(repr(s[i:i+1100]))
