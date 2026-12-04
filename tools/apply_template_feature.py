from pathlib import Path
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')

start = s.index('def build_runpoints(')
end = s.index('def upload_trajectory(')
new = '''TEMPLATE_PATH = ROOT / 'config' / 'trajectory_template.json'


def load_trajectory_template():
    """读取真实历史轨迹模板（config/trajectory_template.json，点序 [longitude, latitude]）。"""
    try:
        data = json.loads(TEMPLATE_PATH.read_text(encoding='utf-8'))
        pts = [(float(x[0]), float(x[1])) for x in (data.get('points') or [])]
        return pts if len(pts) >= 2 else None
    except Exception:
        return None


def _fallback_points(line, start_lat, start_lng):
    pts = [(float(start_lng), float(start_lat))]
    for card in (line.get('lineArray') or []):
        try:
            pts.append((float(card.get('longitude')), float(card.get('latitude'))))
        except Exception:
            continue
    pts.append((float(start_lng), float(start_lat)))
    uniq = [pts[0]]
    for x in pts[1:]:
        if abs(x[0] - uniq[-1][0]) > 1e-9 or abs(x[1] - uniq[-1][1]) > 1e-9:
            uniq.append(x)
    if uniq[-1] != uniq[0]:
        uniq.append(uniq[0])
    return uniq


def build_runpoints(line, start_ts, duration_s, total_m, start_lat, start_lng, samples=30):
    """生成服务端轨迹文件内容（App 的 runpoints 文本格式）。

    优先使用 config/trajectory_template.json 里的**真实历史 GPS 轨迹**（同一跑道），
    没有模板时退化为"起点 + 打卡点 + 回起点"的闭环路线。
    每行：numid,longitude,latitude,flag,累计米数,本地时间（flag: 4起点/1途中/3终点）。
    """
    template = load_trajectory_template()
    if template:
        pts = template
        log('轨迹使用历史模板: %d 个真实 GPS 点' % len(pts))
    else:
        pts = _fallback_points(line, start_lat, start_lng)
    segs = [_haversine(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
            for i in range(len(pts) - 1)]
    total_dist = sum(segs) or 1.0
    t0 = datetime.fromtimestamp(start_ts)
    rows = []
    acc = 0.0
    n = len(pts)
    for i, (lng, lat) in enumerate(pts):
        flag = 4 if i == 0 else (3 if i == n - 1 else 1)
        frac = acc / total_dist
        ts = t0 + timedelta(seconds=float(duration_s) * frac)
        local = '%d/%d/%d %02d:%02d:%02d' % (ts.year, ts.month, ts.day, ts.hour, ts.minute, ts.second)
        meters = round(float(total_m) * frac, 1)
        rows.append('%d,%.6f,%.6f,%d,%s,%s' % (i, lng, lat, flag, meters, local))
        if i < len(segs):
            acc += segs[i]
    return '\\r\\n'.join(rows)


'''
s = s[:start] + new + s[end:]
p.write_text(s, encoding='utf-8')
print('runner build_runpoints replaced')
