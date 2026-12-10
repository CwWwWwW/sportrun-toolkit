#!/usr/bin/env python3
"""wxapkg decrypt / encrypt / unpack / pack tool (WeChat PC V1MMWX format)."""
import argparse, hashlib, struct, sys
from pathlib import Path

try:
    from Crypto.Cipher import AES
except ImportError:
    sys.exit("need pycryptodome: python -m pip install pycryptodome")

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
    assert data.startswith(MAGIC), "not V1MMWX"
    key = derive_key(appid)
    ct = data[6:6 + 1024]
    head = AES.new(key, AES.MODE_CBC, IV).decrypt(ct)
    xk = ord(appid[-2]) if len(appid) >= 2 else DEFAULT_XOR
    tail = bytes(b ^ xk for b in data[6 + 1024:])
    out = head[:1023] + tail
    assert is_plain(out), "decrypt failed: bad magic after decrypt (wrong appid?)"
    return out


def encrypt(data, appid):
    assert is_plain(data), "plain wxapkg expected"
    key = derive_key(appid)
    head = data[:1023] + b"\x00"
    ct = AES.new(key, AES.MODE_CBC, IV).encrypt(head)
    xk = ord(appid[-2]) if len(appid) >= 2 else DEFAULT_XOR
    tail = bytes(b ^ xk for b in data[1023:])
    return MAGIC + ct + tail


def parse(data):
    assert is_plain(data)
    info1, index_len, body_len = struct.unpack_from(">III", data, 1)
    pos = 14
    count = struct.unpack_from(">I", data, pos)[0]
    pos += 4
    entries = []
    for _ in range(count):
        nlen = struct.unpack_from(">I", data, pos)[0]; pos += 4
        name = data[pos:pos + nlen].decode("utf-8"); pos += nlen
        off, size = struct.unpack_from(">II", data, pos); pos += 8
        entries.append((name, off, size))
    return info1, index_len, body_len, entries


def cmd_unpack(a):
    data = Path(a.input).read_bytes()
    if data.startswith(MAGIC):
        data = decrypt(data, a.appid)
    info1, index_len, body_len, entries = parse(data)
    out = Path(a.outdir)
    root = out.resolve()
    print(f"info1=0x{info1:08X} index_len={index_len} body_len={body_len} files={len(entries)}")
    for name, off, size in entries:
        rel = name.lstrip("/")
        dst = (out / rel).resolve()
        if not dst.is_relative_to(root):
            raise SystemExit('拒绝越界解包路径: %r' % name)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data[off:off + size])
    print("unpacked ->", out)
    print("sample:", entries[:5])


def cmd_decrypt(a):
    data = Path(a.input).read_bytes()
    out = decrypt(data, a.appid) if data.startswith(MAGIC) else data
    Path(a.output).write_bytes(out)
    print("decrypted ->", a.output, len(out))


def cmd_encrypt(a):
    data = Path(a.input).read_bytes()
    out = encrypt(data, a.appid) if is_plain(data) else data
    Path(a.output).write_bytes(out)
    print("encrypted ->", a.output, len(out))


def cmd_pack(a):
    root = Path(a.srcdir)
    files = sorted(p for p in root.rglob("*") if p.is_file())
    names = []
    for p in files:
        rel = "/" + p.relative_to(root).as_posix()
        names.append((rel, p))
    # header: 0xBE + 3*4 + 0xED = 14 bytes; then 4-byte count; then entries.
    # index_len excludes the count field; body starts at 18 + index_len.
    index_len = sum(4 + len(n.encode()) + 8 for n, _ in names)
    body_start = 18 + index_len
    data_body = b""
    offsets = []
    cur = body_start
    for n, p in names:
        b = p.read_bytes()
        offsets.append((cur, len(b)))
        cur += len(b)
        data_body += b
    body_len = len(data_body)
    parts = [struct.pack(">I", len(names))]
    for (n, p), (off, size) in zip(names, offsets):
        nb = n.encode()
        parts.append(struct.pack(">I", len(nb)) + nb + struct.pack(">II", off, size))
    index_bytes = b"".join(parts)
    assert len(index_bytes) == 4 + index_len
    header = b"\xBE" + struct.pack(">III", 0, index_len, body_len) + b"\xED"
    out = header + index_bytes + data_body
    Path(a.output).write_bytes(out)
    print(f"packed {len(names)} files -> {a.output} ({len(out)} bytes) index_len={index_len} body_len={body_len}")


def main():
    ap = argparse.ArgumentParser(prog='sportrun wxapkg')
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("unpack"); p.add_argument("input"); p.add_argument("outdir"); p.add_argument("--appid", default=""); p.set_defaults(f=cmd_unpack)
    p = sub.add_parser("decrypt"); p.add_argument("input"); p.add_argument("output"); p.add_argument("--appid", required=True); p.set_defaults(f=cmd_decrypt)
    p = sub.add_parser("encrypt"); p.add_argument("input"); p.add_argument("output"); p.add_argument("--appid", required=True); p.set_defaults(f=cmd_encrypt)
    p = sub.add_parser("pack"); p.add_argument("srcdir"); p.add_argument("output"); p.set_defaults(f=cmd_pack)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
