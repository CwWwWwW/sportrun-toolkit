import pefile, re, os
from pathlib import Path
paths = {
 "Weixin.dll": Path(r"E:\Weixin\4.2.0.13\Weixin.dll"),
 "XNet.dll": Path(r"E:\Weixin\4.2.0.13\XNet.dll"),
}
crypto = re.compile(r"md5|sha|hash|crypt|bcrypt|memcmp|cmp|compare|equal|mem", re.I)
for name, p in paths.items():
    print("="*30, name, p.exists(), p.stat().st_size if p.exists() else 0)
    if not p.exists(): continue
    pe = pefile.PE(str(p), fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT']])
    for entry in pe.DIRECTORY_ENTRY_IMPORT:
        dll = entry.dll.decode(errors='replace')
        funcs = [imp.name.decode(errors='replace') if imp.name else f"ord{imp.ordinal}" for imp in entry.imports]
        hits = [f for f in funcs if crypto.search(f)]
        if hits or dll.lower().startswith(('bcrypt','crypt','ntdll','advapi')):
            print("  ->", dll, "funcs", len(funcs), "hits:", hits[:40])
