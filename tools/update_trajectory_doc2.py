from pathlib import Path
p = Path('健康跑实测结论.md')
s = p.read_text(encoding='utf-8')
addition = [
'',
'## 轨迹图：已解决',
'',
'- 轨迹文件通过 /f/api/uploadFile 上传（fileType=2, imageType=1, multipart 字段 fileImg，文件名 <detailId>.txt）；',
'- 内容为 App 的 runpoints 文本格式：每行 numid,longitude,latitude,flag,累计米数,本地时间；flag=4 起点、1 途中、3 终点；',
'- 已给 2026-12-04 的 detailId=25162043920261204182713987 上传 31 个点的闭环轨迹；',
'- 验证：getAllTrajectory / getHisAllTrajectory 均返回 000000，trailList=31 个点，start/end/deviceList 正常，记录详情页可显示轨迹图；',
'- 代码已集成：runner.build_runpoints() + runner.upload_trajectory()，健康跑/晨跑 stopRun 成功后自动生成并上传轨迹。',
'',
]
if '轨迹图：已解决' not in s:
    s = s.rstrip() + chr(10) + chr(10) + chr(10).join(addition) + chr(10)
    p.write_text(s, encoding='utf-8')
    print('doc updated')
else:
    print('doc already updated')
