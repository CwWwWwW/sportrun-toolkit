import sqlite3, shutil, json, os
from pathlib import Path
src = Path(os.path.expandvars(r'%APPDATA%\Tencent\xwechat\radium\users\0494ce1849e82459a576fffef245ba21\applet\data\8'))
work = Path('work'); work.mkdir(exist_ok=True)
for f in ['applet.db','applet.db-wal']:
    if (src/f).exists():
        shutil.copy2(src/f, work/f)
db = sqlite3.connect(str(work/'applet.db'))
cur = db.cursor()
print('== tables ==')
for (name,) in cur.execute("select name from sqlite_master where type='table'"):
    print(name)
print()
for (name,) in cur.execute("select name from sqlite_master where type='table'"):
    try:
        cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{name}")')]
        cnt = cur.execute(f'select count(*) from "{name}"').fetchone()[0]
        print('---', name, cnt, cols)
    except Exception as e:
        print('ERR', name, e)

