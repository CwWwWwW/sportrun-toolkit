from pathlib import Path
p = Path('健康跑实测结论.md')
s = p.read_text(encoding='utf-8')
addition = [
'',
'## 轨迹模板：用本人历史真实跑步轨迹',
'',
'- 通过 hisRuntermRecord 读到历史记录：2025-2026 学年 2 个学期，validCount 24 / 15，共 30 条同跑道有效记录；',
'- 选取 2025-11-18 07:17:02 的 detailId=2516204392025101807170231（1.51km，lineId 与当前一致）作为模板，共 600 个真实 GPS 点；',
'- 保存到 config/trajectory_template.json（点序 [longitude, latitude]），已提交到私密仓库；',
'- runner.build_runpoints() 优先使用该模板，按本次跑步时长/里程重新计算累计米数与时间，点位保持真实历史轨迹；',
'- 2026-12-04 记录已用模板重新上传：getAllTrajectory 返回 600 个点，首尾坐标与模板一致，轨迹图与历史真实跑步一致。',
'',
- 风险提示：如果服务端将来做“历史轨迹重复度”检测，固定模板长期复用可能被识别；可随时替换 config/trajectory_template.json 为另一条历史记录。
'',
]
if '轨迹模板：用本人历史真实跑步轨迹' not in s:
    s = s.rstrip() + chr(10) + chr(10) + chr(10).join(addition) + chr(10)
    p.write_text(s, encoding='utf-8')
    print('doc updated')
else:
    print('doc already updated')
