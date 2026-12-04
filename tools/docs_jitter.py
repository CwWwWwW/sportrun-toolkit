from pathlib import Path
p = Path('健康跑实测结论.md')
s = p.read_text(encoding='utf-8')
section = '''

## 轨迹随机化：每次细微差异（2026-12-04 19:34 更新）

- 每次跑步上传轨迹前，对模板中非打卡点加小幅随机偏移：高斯扰动，最大 1.0 米；
- 距 4 个打卡点 3 米内的模板点保持固定，并把每个打卡点最近的模板点精确对齐到打卡点坐标；
- 实测：普通点最大偏移 <=1.0m；两次生成的点序列不同；4 个打卡点到轨迹的最小距离均为 0.0000m；
- 已重新上传到 2026-12-04 记录，服务端返回 600 点，4 个打卡点全部精确命中；
- 代码位置：runner.jitter_trajectory()，由 build_runpoints() 自动调用。
'''
if '轨迹随机化' not in s:
    s = s.rstrip() + section
    p.write_text(s, encoding='utf-8')
    print('doc updated')
else:
    print('doc already updated')
