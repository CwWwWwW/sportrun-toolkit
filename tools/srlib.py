"""SportRun PC patcher library: parse/rebuild wxapkg preserving entry order."""
import struct, hashlib, os, shutil
from pathlib import Path

try:
    from Crypto.Cipher import AES
except ImportError:
    raise SystemExit("pycryptodome required")

MAGIC = b"V1MMWX"
SALT = b"saltiest"
IV = b"the iv: 16 bytes"
ITER = 1000
DEFAULT_XOR = 0x66


def is_plain(d):
    return len(d) >= 14 and d[0] == 0xBE and d[13] == 0xED


def derive_key(appid):
    return hashlib.pbkdf2_hmac("sha1", appid.encode(), SALT, ITER, 32)


def decrypt(data, appid):
    if is_plain(data):
        return data
    assert data.startswith(MAGIC), "not V1MMWX"
    key = derive_key(appid)
    head = AES.new(key, AES.MODE_CBC, IV).decrypt(data[6:6 + 1024])
    xk = ord(appid[-2]) if len(appid) >= 2 else DEFAULT_XOR
    tail = bytes(b ^ xk for b in data[6 + 1024:])
    out = head[:1023] + tail
    assert is_plain(out), "decrypt failed (wrong appid?)"
    return out


def encrypt(data, appid):
    assert is_plain(data)
    key = derive_key(appid)
    ct = AES.new(key, AES.MODE_CBC, IV).encrypt(data[:1023] + b"\x00")
    xk = ord(appid[-2]) if len(appid) >= 2 else DEFAULT_XOR
    tail = bytes(b ^ xk for b in data[1023:])
    return MAGIC + ct + tail


class Wxapkg:
    def __init__(self, raw, appid):
        self.appid = appid
        self.plain = decrypt(raw, appid)
        self.info1, self.index_len, self.body_len, entries = self._parse()
        self.order = [n for n, _, _ in entries]
        self.files = {}
        for n, off, size in entries:
            self.files[n] = bytes(self.plain[off:off + size])

    def _parse(self):
        d = self.plain
        info1, index_len, body_len = struct.unpack_from(">III", d, 1)
        pos = 14
        count = struct.unpack_from(">I", d, pos)[0]; pos += 4
        entries = []
        for _ in range(count):
            nlen = struct.unpack_from(">I", d, pos)[0]; pos += 4
            name = d[pos:pos + nlen].decode("utf-8"); pos += nlen
            off, size = struct.unpack_from(">II", d, pos); pos += 8
            entries.append((name, off, size))
        return info1, index_len, body_len, entries

    def build(self):
        index_len = 4 + sum(4 + len(n.encode()) + 8 for n in self.order)
        body_start = 14 + index_len
        parts = [struct.pack(">I", len(self.order))]
        body = b""
        cur = body_start
        offs = []
        for n in self.order:
            b = self.files[n]
            offs.append((cur, len(b)))
            cur += len(b)
            body += b
        for n, (off, size) in zip(self.order, offs):
            nb = n.encode()
            parts.append(struct.pack(">I", len(nb)) + nb + struct.pack(">II", off, size))
        return b"\xBE" + struct.pack(">III", self.info1, index_len, len(body)) + b"\xED" + b"".join(parts) + body

    def save(self, path):
        raw = encrypt(self.build(), self.appid)
        Path(path).write_bytes(raw)
        return len(raw)


def find_pkg():
    base = Path(os.environ["APPDATA"]) / "Tencent/xwechat/radium/users"
    hits = list(base.glob("*/applet/packages/wx38e861eeabefe867/*/__APP__.wxapkg"))
    if not hits:
        raise SystemExit("SportRun package not found in WeChat cache")
    hits.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return hits[0]
