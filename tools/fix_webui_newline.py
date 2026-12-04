from pathlib import Path
p = Path('src/sportrun/webui.py')
lines = p.read_text(encoding='utf-8').splitlines()
out = []
i = 0
fixed = False
while i < len(lines):
    if lines[i].strip() == "writer.write('":
        # 下一行是 [异常]，再下一行以 ' + traceback 开头
        if i + 2 < len(lines) and '[异常]' in lines[i + 1] and 'traceback.format_exc' in lines[i + 2]:
            out.append("            writer.write(chr(10) + '[异常]' + chr(10) + traceback.format_exc())")
            i += 3
            fixed = True
            continue
    out.append(lines[i])
    i += 1
p.write_text('\n'.join(out) + '\n', encoding='utf-8')
print('fixed multiline:', fixed)
