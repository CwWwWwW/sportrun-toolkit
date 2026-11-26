import sys, hashlib, shutil
from pathlib import Path
sys.path.insert(0, 'tools')
import srlib

APPID = 'wx38e861eeabefe867'
pkg = srlib.find_pkg()
backup = Path('backup/wx38e861eeabefe867_v58___APP__.original.wxapkg')
raw_orig = backup.read_bytes()
p = srlib.Wxapkg(raw_orig, APPID)
key = '/app-service.js'
js = p.files[key].decode('utf-8')
needle = '"windowsmac".includes(this.globalData.platform)'
print('needle len', len(needle), 'count', js.count(needle))
repl = '!1' + '/*' + (' ' * (len(needle) - 6)) + '*/'
assert len(repl) == len(needle), (len(repl), len(needle))
js2 = js.replace(needle, repl)
assert len(js2) == len(js), 'size changed'
p.files[key] = js2.encode('utf-8')
new_plain = p.build()
print('plain size orig/new:', len(p.plain), len(new_plain))
raw_patched = srlib.encrypt(new_plain, APPID)
print('raw size orig/new:', len(raw_orig), len(raw_patched))
Path('work/__APP__.samesize.wxapkg').write_bytes(raw_patched)
pkg.write_bytes(raw_patched)
print('written to cache; md5', hashlib.md5(raw_patched).hexdigest())
chk = srlib.Wxapkg(pkg.read_bytes(), APPID)
print('verify platform check removed:', b'"windowsmac".includes' not in chk.files[key])
