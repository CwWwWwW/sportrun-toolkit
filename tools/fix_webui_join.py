from pathlib import Path
p = Path('src/sportrun/webui.py')
lines = p.read_text(encoding='utf-8').splitlines()
out = []
i = 0
fixed = 0
while i < len(lines):
    if lines[i].strip() == "return '" and i + 1 < len(lines) and lines[i + 1].lstrip().startswith("'.join(out)"):
        out.append("    return chr(10).join(out)")
        i += 2
        fixed += 1
        continue
    out.append(lines[i])
    i += 1
p.write_text('\n'.join(out) + '\n', encoding='utf-8')
print('fixed joins:', fixed)
