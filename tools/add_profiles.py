from pathlib import Path
p = Path('src/sportrun/opsec.py')
s = p.read_text(encoding='utf-8')
start = s.index('PROFILE_PRESETS = [')
end = s.index(']', s.index('MiniProgramEnv/android\'}')) + 1
new = '''PROFILE_PRESETS = [
    {'name': 'xiaomi-m2012k11ac', 'brand': 'Xiaomi', 'model': 'M2012K11AC', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; M2012K11AC Build/TKQ1.220829.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'xiaomi-13', 'brand': 'Xiaomi', 'model': '2211133C', 'os': 'Android 14',
     'ua': 'Mozilla/5.0 (Linux; Android 14; 2211133C Build/UKQ1.231003.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.6261.120 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'redmi-note12', 'brand': 'Redmi', 'model': '22111317C', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; 22111317C Build/TKQ1.221013.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'redmi-k60', 'brand': 'Redmi', 'model': '23013RK75C', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; 23013RK75C Build/TKQ1.221114.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'huawei-mate40', 'brand': 'HUAWEI', 'model': 'NOH-AN00', 'os': 'Android 12',
     'ua': 'Mozilla/5.0 (Linux; Android 12; NOH-AN00 Build/HUAWEINOH-AN00; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/114.0.5735.196 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'honor-90', 'brand': 'HONOR', 'model': 'REA-AN00', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; REA-AN00 Build/HONORREA-AN00; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'oppo-findx6', 'brand': 'OPPO', 'model': 'PGFM10', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; PGFM10 Build/TP1A.220905.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'vivo-x90', 'brand': 'vivo', 'model': 'V2241A', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; V2241A Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'oneplus-11', 'brand': 'OnePlus', 'model': 'PHB110', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; PHB110 Build/TP1A.220905.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'samsung-s23', 'brand': 'samsung', 'model': 'SM-S9110', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; SM-S9110 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
]'''
s = s[:start] + new + s[end:]
p.write_text(s, encoding='utf-8')
print('profiles added')
