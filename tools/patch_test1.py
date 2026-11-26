import sys, json, re, hashlib, shutil
from pathlib import Path
sys.path.insert(0, 'tools')
import srlib

APPID = 'wx38e861eeabefe867'
pkg = srlib.find_pkg()
backup = Path('backup/wx38e861eeabefe867_v58___APP__.original.wxapkg')
raw = backup.read_bytes()
p = srlib.Wxapkg(raw, APPID)
key = '/app-service.js'
js = p.files[key].decode('utf-8')
print('original marker count:', js.count('SRPATCH|'))
print('platform check occurrences:', js.count('"windowsmac".includes(this.globalData.platform)'))
js = js.replace('"windowsmac".includes(this.globalData.platform)', '!1')
marker = ';(function(){try{console.log("SRPATCH|v1|loaded|"+JSON.stringify({platform:wx.getSystemInfoSync().platform,model:wx.getSystemInfoSync().model,system:wx.getSystemInfoSync().system,version:wx.getSystemInfoSync().version}));}catch(e){console.log("SRPATCH|v1|err|"+e)}})();\n'
js = marker + js
p.files[key] = js.encode('utf-8')
n = p.save(pkg)
print('patched size', n)
chk = srlib.Wxapkg(pkg.read_bytes(), APPID)
cjs = chk.files[key]
print('verify marker:', b'SRPATCH|v1|loaded' in cjs, 'verify bypass:', b'"windowsmac".includes' not in cjs, 'check now !1:', b'!1)return this.globalData.platformStatus=1' in cjs)
print('pkg md5 now', hashlib.md5(pkg.read_bytes()).hexdigest())
