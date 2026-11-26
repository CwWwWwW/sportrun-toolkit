import zstandard, re
from pathlib import Path
p = Path(r"C:\Users\PC\.dsh\sessions\--C-Users-PC-Documents-deepseek-harness-default-workspace--\session-a005b58d-ef0a-44df-ad59-07a4e7d97f98\session.v4.jsonl.zstd")
dctx = zstandard.ZstdDecompressor()
chunks = []
with p.open('rb') as f:
    reader = dctx.stream_reader(f, read_across_frames=True)
    while True:
        b = reader.read(1 << 20)
        if not b: break
        chunks.append(b)
data = b''.join(chunks)
text = data.decode('utf-8','replace')
print("chars", len(text), "lines", text.count("\n"))
Path('work/session_a005.txt').write_text(text, encoding='utf-8')
for kw in ['sqlcipher','SQLCipher','wechat','WeChat','微信','解密','数据库','decrypt','wcdb']:
    print(kw, text.count(kw))
lines = text.splitlines()
seen = 0
for i, line in enumerate(lines):
    if any(k in line for k in ['sqlcipher','SQLCipher','wcdb','WCDB','db_key','微信数据库','解密']):
        print("LINE", i, line[:400])
        seen += 1
        if seen >= 15: break
print("first 300 chars:", text[:300])
