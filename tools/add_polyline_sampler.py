from pathlib import Path
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')

sampler = '''def _sample_polyline(points, n):
    """按距离等分采样折线，返回 n+1 个点。"""
    if len(points) < 2:
        return list(points)
    segs = [_haversine(points[i][0], points[i][1], points[i + 1][0], points[i + 1][1])
            for i in range(len(points) - 1)]
    total = sum(segs) or 1.0
    out = []
    for i in range(n + 1):
        target = total * i / n
        acc = 0.0
        lng, lat = points[0]
        for k, seg in enumerate(segs):
            if target <= acc + seg or k == len(segs) - 1:
                t = (target - acc) / seg if seg else 0.0
                t = max(0.0, min(1.0, t))
                lng = points[k][0] + (points[k + 1][0] - points[k][0]) * t
                lat = points[k][1] + (points[k + 1][1] - points[k][1]) * t
                break
            acc += seg
        out.append((lng, lat))
    return out


'''
anchor = 'def build_runpoints('
assert anchor in s
s = s.replace(anchor, sampler + anchor, 1)
s = s.replace('        pts = _fallback_points(line, start_lat, start_lng)',
              '        pts = _sample_polyline(_fallback_points(line, start_lat, start_lng), max(2, samples))')
p.write_text(s, encoding='utf-8')
print('fallback sampler added')
