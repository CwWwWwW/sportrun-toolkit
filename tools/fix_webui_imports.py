from pathlib import Path
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')
old = "import contextlib, html, json, secrets, sys, threading, time, traceback, urllib.parse, webbrowser\nfrom datetime import datetime"
new = "import contextlib, html, json, os, secrets, sys, tempfile, threading, time, traceback, urllib.parse, webbrowser\nfrom datetime import datetime\nfrom pathlib import Path"
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('imports fixed')
