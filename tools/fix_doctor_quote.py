from pathlib import Path
p = Path('src/sportrun/doctor.py')
s = p.read_text(encoding='utf-8')
bad = '                            \\"(Get-Item ' + chr(39) + '%s' + chr(39) + ').VersionInfo.FileVersion\\" % exe])).strip()'
good = '                            "(Get-Item ' + chr(39) + '%s' + chr(39) + ').VersionInfo.FileVersion" % exe])).strip()'
if bad in s:
    s = s.replace(bad, good)
else:
    # fallback: replace any line containing VersionInfo.FileVersion
    lines = s.splitlines()
    for i, line in enumerate(lines):
        if 'VersionInfo.FileVersion' in line and 'Get-Item' in line:
            lines[i] = good
    s = '\n'.join(lines)
p.write_text(s, encoding='utf-8')
print('patched doctor line')
