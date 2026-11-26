import sys, hashlib, shutil
sys.path.insert(0, 'tools')
from pathlib import Path
import wxapkg_tool as W

appid = 'wx38e861eeabefe867'
src = Path.home()/r'AppData/Roaming/Tencent/xwechat/radium/users/0494ce1849e82459a576fffef245ba21/applet/packages/wx38e861eeabefe867/58/__APP__.wxapkg'
raw = src.read_bytes()
plain = W.decrypt(raw, appid)
print('orig md5(raw)=', hashlib.md5(raw).hexdigest(), 'len', len(raw))
print('plain magic ok', W.is_plain(plain), 'len', len(plain))
# unpack to temp then repack
info1, index_len, body_len, entries = W.parse(plain)
tmp = Path('work/roundtrip'); shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
for name, off, size in entries:
    dst = tmp/name.lstrip('/')
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(plain[off:off+size])
print('files', len(entries))
# repack manually using same logic as tool
import struct
files = sorted(p for p in tmp.rglob('*') if p.is_file())
names = [('/'+p.relative_to(tmp).as_posix(), p) for p in files]
index_len2 = sum(4+len(n.encode())+8 for n,_ in names)
body_start = 18 + index_len2
parts=[struct.pack('>I', len(names))]
body=b''; cur=body_start
offsets=[]
for n,p in names:
    b=p.read_bytes(); offsets.append((cur,len(b))); cur+=len(b); body+=b
for (n,p),(off,size) in zip(names, offsets):
    nb=n.encode(); parts.append(struct.pack('>I',len(nb))+nb+struct.pack('>II',off,size))
idx=b''.join(parts)
packed = b'\xBE'+struct.pack('>III', info1, index_len2, len(body))+b'\xED'+idx+body
print('repacked len', len(packed), 'identical to plain:', packed==plain)
if packed!=plain:
    for i,(a,b) in enumerate(zip(packed,plain)):
        if a!=b:
            print('first diff at', i, packed[i-8:i+16], plain[i-8:i+16]); break
enc = W.encrypt(packed, appid)
print('re-encrypt identical to raw:', enc==raw, 'len', len(enc))

