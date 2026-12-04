from pathlib import Path
p = Path('src/sportrun/morning.py')
s = p.read_text(encoding='utf-8')
old = """    res = A.start_run(CAMPUS, line, lat, lng, run_type=1)
    A.log('晨跑 startRun: %s %s | %s' % (res.get('retcode'), res.get('retmsg'),
                                        json.dumps(res, ensure_ascii=False)[:500]))
    if res.get('retcode') != '000000':
        return 1, 'startRun rejected: %s %s' % (res.get('retcode'), res.get('retmsg'))
"""
new = """    res = A.start_run(CAMPUS, line, lat, lng, run_type=1)
    A.log('晨跑 startRun: %s %s | %s' % (res.get('retcode'), res.get('retmsg'),
                                        json.dumps(res, ensure_ascii=False)[:500]))
    if res.get('retcode') == '000012':
        A.log('startRun 提示存在未结束跑步 detailId=%s，先结束并重试...' % res.get('detailId'))
        A.clear_unfinished_run(res.get('detailId'))
        res = A.start_run(CAMPUS, line, lat, lng, run_type=1)
        A.log('晨跑 startRun(retry): %s %s' % (res.get('retcode'), res.get('retmsg')))
    if res.get('retcode') != '000000':
        return 1, 'startRun rejected: %s %s' % (res.get('retcode'), res.get('retmsg'))
"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('morning retry patched')
