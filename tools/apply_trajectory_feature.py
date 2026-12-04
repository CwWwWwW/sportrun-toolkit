from pathlib import Path

p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')
s = s.replace('import argparse, hashlib, json, random, subprocess, sys, time',
              'import argparse, hashlib, json, math, random, subprocess, sys, time')

helpers = '''def _haversine(lng1, lat1, lng2, lat2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    h = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def build_runpoints(line, start_ts, duration_s, total_m, start_lat, start_lng, samples=30):
    """生成服务端轨迹文件内容（App 的 runpoints 文本格式）。

    每行：numid,longitude,latitude,flag,累计米数,本地时间
    flag: 4=起点, 1=途中, 3=终点。
    """
    pts = [(float(start_lng), float(start_lat))]
    for card in (line.get('lineArray') or []):
        try:
            lng = float(card.get('longitude')); lat = float(card.get('latitude'))
        except Exception:
            continue
        pts.append((lng, lat))
    pts.append((float(start_lng), float(start_lat)))
    # 去重相邻重复点（起点可能同时是第一个打卡点）
    uniq = [pts[0]]
    for x in pts[1:]:
        if abs(x[0] - uniq[-1][0]) > 1e-9 or abs(x[1] - uniq[-1][1]) > 1e-9:
            uniq.append(x)
    if uniq[-1] != uniq[0]:
        uniq.append(uniq[0])
    segs = [_haversine(uniq[i][0], uniq[i][1], uniq[i + 1][0], uniq[i + 1][1])
            for i in range(len(uniq) - 1)]
    loop_len = sum(segs) or 1.0
    rows = []
    n = max(2, samples)
    t0 = datetime.fromtimestamp(start_ts)
    for i in range(n + 1):
        dist = loop_len * i / n
        acc = 0.0
        lng, lat = uniq[0]
        for k, seg in enumerate(segs):
            if dist <= acc + seg or k == len(segs) - 1:
                t = (dist - acc) / seg if seg else 0.0
                t = max(0.0, min(1.0, t))
                lng = uniq[k][0] + (uniq[k + 1][0] - uniq[k][0]) * t
                lat = uniq[k][1] + (uniq[k + 1][1] - uniq[k][1]) * t
                break
            acc += seg
        flag = 4 if i == 0 else (3 if i == n else 1)
        ts = t0 + timedelta(seconds=float(duration_s) * i / n)
        local = '%d/%d/%d %02d:%02d:%02d' % (ts.year, ts.month, ts.day, ts.hour, ts.minute, ts.second)
        meters = round(float(total_m) * i / n, 1)
        rows.append('%d,%.6f,%.6f,%d,%s,%s' % (i, lng, lat, flag, meters, local))
    return '\\r\\n'.join(rows)


def upload_trajectory(detail_id, runpoints_text):
    """把 runpoints 文本作为轨迹文件上传（App 走 /f/api/uploadFile，fileType=2）。"""
    batch = int(time.time() * 1000)
    base = {'openid': OPENID, 'fileType': 2, 'imageType': 1, 'batchNo': batch}
    sign = md5(sort_key(base, DATAKEY))
    files = {'fileImg': ('%s.txt' % detail_id, runpoints_text.encode('utf-8'), 'text/plain')}
    data = {'openid': OPENID, 'fileType': 2, 'imageType': 1, 'schoolId': '',
            'batchNo': batch, 'sign': sign, 'detailId': str(detail_id), 'uploadImagetype': ''}
    try:
        r = requests.post(API + '/f/api/uploadFile', files=files, data=data,
                          headers={'User-Agent': UA}, timeout=30)
        try:
            return r.json()
        except Exception:
            return {'retcode': 'PARSE_ERR', 'raw': r.text[:300], 'http': r.status_code}
    except Exception as e:
        return {'retcode': 'EXC', 'retmsg': str(e)}


'''
anchor = '# ---------------- 主流程 ----------------'
assert anchor in s
s = s.replace(anchor, helpers + anchor, 1)

old = """    res2 = stop_run(detail_id, end_ts, mileage, ma, seq_sum)
    log('stopRun: %s %s' % (res2.get('retcode'), res2.get('retmsg')))
    log('stopRun 响应: %s' % json.dumps(res2, ensure_ascii=False)[:1000])
"""
new = """    res2 = stop_run(detail_id, end_ts, mileage, ma, seq_sum)
    log('stopRun: %s %s' % (res2.get('retcode'), res2.get('retmsg')))
    log('stopRun 响应: %s' % json.dumps(res2, ensure_ascii=False)[:1000])
    trajectory = {}
    if res2.get('retcode') == '000000':
        try:
            rp = build_runpoints(line, start_ts, times_sum, total_m, start_lat, start_lng)
            trajectory = upload_trajectory(detail_id, rp)
            log('轨迹上传: %s %s' % (trajectory.get('retcode'), trajectory.get('retmsg')))
        except Exception as e:
            log('轨迹上传异常: %s' % e)
"""
assert old in s
s = s.replace(old, new)
s = s.replace("'run_resp': {k: res.get(k)", "'trajectory_resp': trajectory,\n                'run_resp': {k: res.get(k)")
p.write_text(s, encoding='utf-8')
print('runner trajectory patched')

# morning.py: after stop success upload trajectory
p = Path('src/sportrun/morning.py')
s = p.read_text(encoding='utf-8')
old = """    home = A.get_home()
    A.log('晨跑后 getHome: runScore=%s retmsg=%s' % (home.get('runScore'), home.get('retmsg')))
    ok = res2.get('retcode') == '000000'
"""
new = """    home = A.get_home()
    A.log('晨跑后 getHome: runScore=%s retmsg=%s' % (home.get('runScore'), home.get('retmsg')))
    ok = res2.get('retcode') == '000000'
    if ok:
        try:
            rp = A.build_runpoints(line, t0, times_sum, total_m, lat, lng)
            tr = A.upload_trajectory(detail, rp)
            A.log('晨跑轨迹上传: %s %s' % (tr.get('retcode'), tr.get('retmsg')))
        except Exception as e:
            A.log('晨跑轨迹上传异常: %s' % e)
"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('morning trajectory patched')
