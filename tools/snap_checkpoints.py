from pathlib import Path
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')
old = """    points = [(float(p[0]), float(p[1])) for p in points]
    fixed = set()
    for i, (lng, lat) in enumerate(points):
        if any(_haversine(lng, lat, cp[0], cp[1]) <= keep_radius_m for cp in cps):
            fixed.add(i)
"""
new = """    points = [[float(p[0]), float(p[1])] for p in points]
    fixed = set()
    for i, (lng, lat) in enumerate(points):
        if any(_haversine(lng, lat, cp[0], cp[1]) <= keep_radius_m for cp in cps):
            fixed.add(i)
    # 每个打卡点：把最近的模板点对齐到打卡点精确坐标（保证轨迹穿过 4 个记录点）
    used = set()
    for cp in cps:
        best = None
        best_d = 1e18
        for i, p in enumerate(points):
            if i in used:
                continue
            d = _haversine(p[0], p[1], cp[0], cp[1])
            if d < best_d:
                best_d = d
                best = i
        if best is not None:
            points[best] = [cp[0], cp[1]]
            used.add(best)
            fixed.add(best)
"""
assert old in s
s = s.replace(old, new)
# return tuples
s = s.replace("""        out.append((lng, lat))""", """        out.append((lng, lat))""")
p.write_text(s, encoding='utf-8')
print('checkpoint snapping added')
