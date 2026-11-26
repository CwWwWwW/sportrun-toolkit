import zstandard, re, json
from pathlib import Path
root = Path(r"C:\Users\PC\.dsh\sessions")
kws = ['sqlcipher','SQLCipher','wcdb','WCDB','PyWxDump','wxdump','wechat-dump','数据库破解','数据库解密','解密微信','wechat db','decrypt_wechat']
dctx = zstandard.ZstdDecompressor()
for z in sorted(root.rglob("*.zstd")):
    try:
        with z.open('rb') as f:
            reader = dctx.stream_reader(f, read_across_frames=True)
            data = reader.read()
        text = data.decode('utf-8','replace')
    except Exception as e:
        print("ERR", z, e); continue
    hits = {k: text.count(k) for k in kws if text.count(k) > 0}
    head = text[:400]
    print("="*100)
    print(z.parent.name, "chars", len(text), "hits", hits)
    if hits.get('sqlcipher') or hits.get('SQLCipher') or hits.get('WCDB') or hits.get('wcdb') or hits.get('PyWxDump') or hits.get('wxdump'):
        # print contexts
        for k in ['sqlcipher','SQLCipher','WCDB','wcdb','PyWxDump','wxdump','数据库破解','数据库解密','解密微信']:
            for m in list(re.finditer(re.escape(k), text))[:3]:
                s=max(0,m.start()-300); e=min(len(text), m.end()+600)
                print("CTX", k, ":", text[s:e].replace("\n"," ")[:900])
