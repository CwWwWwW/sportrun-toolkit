from pathlib import Path
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')

fn = '''TRAJECTORY_JITTER_M = 1.0      # 每次跑步最大随机偏移（米），保持很小
TRAJECTORY_KEEP_RADIUS_M = 3.0  # 打卡点附近这个范围内的点视为“记录点”，固定不偏移


def jitter_trajectory(points, line, max_m=TRAJECTORY_JITTER_M,
                      keep_radius_m=TRAJECTORY_KEEP_RADIUS_M):
    """对模板轨迹的普通点加小幅随机偏移，打卡点附近的点保持固定。

    返回 (新点列表, 固定点数量)。偏移量很小（最大 max_m 米），模拟每次跑步的细微差异。
    """
    cps = []
    for card in (line.get('lineArray') or []):
        try:
            cps.append((float(card.get('longitude')), float(card.get('latitude'))))
        except Exception:
            continue
    points = [(float(p[0]), float(p[1])) for p in points]
    fixed = set()
    for i, (lng, lat) in enumerate(points):
        if any(_haversine(lng, lat, cp[0], cp[1]) <= keep_radius_m for cp in cps):
            fixed.add(i)
    if not points:
        return points, 0
    lat0 = sum(p[1] for p in points) / len(points)
    m_per_deg_lat = 111320.0
    m_per_deg_lng = max(1.0, 111320.0 * math.cos(math.radians(lat0)))
    out = []
    for i, (lng, lat) in enumerate(points):
        if i in fixed:
            out.append((lng, lat))
            continue
        r = min(max_m, abs(random.gauss(0.0, max_m / 2.8)))
        theta = random.uniform(0.0, 2.0 * math.pi)
        out.append((lng + (r * math.cos(theta)) / m_per_deg_lng,
                    lat + (r * math.sin(theta)) / m_per_deg_lat))
    return out, len(fixed)


'''
anchor = 'def build_runpoints('
assert anchor in s
s = s.replace(anchor, fn + anchor, 1)

old = """    if template:
        pts = template
        log('轨迹使用历史模板: %d 个真实 GPS 点' % len(pts))
    else:
        pts = _sample_polyline(_fallback_points(line, start_lat, start_lng), max(2, samples))"""
new = """    if template:
        pts, fixed_n = jitter_trajectory(template, line)
        log('轨迹使用历史模板 + 轻微随机偏移: %d 个点（其中打卡点附近固定 %d 个）' % (len(pts), fixed_n))
    else:
        pts = _sample_polyline(_fallback_points(line, start_lat, start_lng), max(2, samples))"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('jitter added')
