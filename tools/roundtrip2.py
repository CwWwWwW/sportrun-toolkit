import struct, hashlib, sys
from pathlib import Path
sys.path.insert(0, 'tools')
import wxapkg_tool as W

appid='wx38e861eeabefe867'
src = Path.home()/r'AppData/Roaming/Tencent/xwechat/radium/users/0494ce1849e82459a576fffef245ba21/applet/packages/wx38e861eeabefe867/58/__APP__.wxapkg'
raw=src.read_bytes(); plain=W.decrypt(raw, appid)
info1,index_len,body_len,entries = W.parse(plain)
print('info1',hex(info1),'index_len',index_len,'body_len',body_len,'count',len(entries))
# preserve order
data = {name: plain[off:off+size] for name,off,size in entries}
order = [name for name,off,size in entries]
entries_sz = sum(4+len(n.encode())+8 for n in order)
idx_len = 4+entries_sz
body_start = 14+idx_len
parts=[struct.pack('>I',len(order))]
body=b''; cur=body_start; offs=[]
for n in order:
    b=data[n]; offs.append((cur,len(b))); cur+=len(b); body+=b
for n,(off,size) in zip(order,offs):
    nb=n.encode(); parts.append(struct.pack('>I',len(nb))+nb+struct.pack('>II',off,size))
packed=b'\xBE'+struct.pack('>III',info1,idx_len,len(body))+b'\xED'+b''.join(parts)+body
print('len', len(packed), 'identical:', packed==plain)
if packed!=plain:
    for i,(a,b) in enumerate(zip(packed,plain)):
        if a!=b: print('diff at',i,packed[i-8:i+24],plain[i-8:i+24]); break
enc=W.encrypt(packed,appid)
print('re-encrypt identical to raw:', enc==raw)

