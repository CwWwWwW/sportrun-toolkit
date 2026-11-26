import re, json
from pathlib import Path
js = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
print('len', len(js))
apis = sorted(set(re.findall(r'"(/f/[A-Za-z0-9_/?=&]+)"', js)))
print('API endpoints (%d):' % len(apis))
for a in apis: print('  ', a)
kws = ['startRun','runPoint','stopRun','savePoint','positionCount','seqNo','metersArray','punchBlue','swipeStatus','polygon','checkType','timeStatus','getWeRunData','accelerometer','startAccelerometer','mock','isMock','latitude','longitude','checkPoint','pointList','random','speed','pace','getDistance','getLocation','onLocationChange','startLocationUpdate','getSetting','getNetworkType','swipe']
print()
for kw in kws:
    print(kw, js.count(kw))
