import pefile, re, os
from pathlib import Path
apps = {
 "WeChatAppEx": Path(os.path.expandvars(r"%APPDATA%\Tencent\xwechat\XPlugin\Plugins\RadiumWMPF\WeChatAppEx.exe")),
 "flue.dll": Path(os.path.expandvars(r"%APPDATA%\Tencent\xwechat\XPlugin\Plugins\RadiumWMPF\26073\extracted\runtime\flue.dll")),
 "ComponentVerification": Path(os.path.expandvars(r"%APPDATA%\Tencent\xwechat\XPlugin\Plugins\RadiumWMPF\26073\extracted\runtime\ComponentVerification.dll")),
}
crypto = re.compile(r"md5|sha|hash|crypt|bcrypt|memcmp|cmp|rnd|rand|rc4|aes", re.I)
for name, p in apps.items():
    print("="*30, name, p, p.exists())
    if not p.exists(): continue
    pe = pefile.PE(str(p), fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT']])
    for entry in pe.DIRECTORY_ENTRY_IMPORT:
        dll = entry.dll.decode(errors='replace')
        funcs = [imp.name.decode(errors='replace') if imp.name else f"ord{imp.ordinal}" for imp in entry.imports]
        hits = [f for f in funcs if crypto.search(f)]
        print("  ->", dll, "funcs", len(funcs), "hits:", hits[:40])
