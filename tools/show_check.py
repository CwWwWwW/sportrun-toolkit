import sys
sys.path.insert(0,'tools')
import srlib
from pathlib import Path
backup = Path('backup/wx38e861eeabefe867_v58___APP__.original.wxapkg')
p = srlib.Wxapkg(backup.read_bytes(), 'wx38e861eeabefe867')
key = '/app-service.js'
js = p.files[key].decode()
i = js.find('windowsmac')
print(repr(js[i-260:i+140]))
