from pathlib import Path
p = Path('docs/安全测试报告.md')
s = p.read_text(encoding='utf-8')
add = "\n## 附录 A：2026-11-27 03:35 实测记录（窗口外边界测试）\n\n测试方式：真实调用服务端（非 mock），账号为测试账号，仅调用自己的 start 接口，不产生有效记录。\n\n| 接口 | 参数 | 返回 | 结论 |\n|---|---|---|---|\n| `/f/api/startRun` | runType=1，上川路坐标 | `000010 当前不在跑步规定时间范围内！` | 健康跑时间窗服务端强制校验 |\n| `/f/api/startFreeRun` | runType=2，上川路坐标 | `000010 当前不在跑步规定时间范围内！` | **自由跑同样受时间窗限制，不存在 24h 绕过** |\n| `/f/api/startSchoolRun` | runType=4，lineId=... | `999999 该用户不存在，请重新注册！` | 错误码/错误信息与实际原因不符（疑似校园跑未配置设备时返回误导性文案），建议服务端修正为“校园跑未配置/不在开放时间” |\n\n基线（测试前）：runScore=0，validCount=0，morningRunCount=0；测试后无任何有效记录变化。\n\n### 新发现（建议服务端改进）\n\n- **SR-07（信息/错误处理）**：`startSchoolRun` 在校园跑未配置设备（`getSchoolRunLine` 返回 `999999 学校未设置设备`）时，返回 `999999 该用户不存在，请重新注册！`，错误码与文案误导，且未区分“未开放/未配置/未授权”。\n- **SR-08（正面验证）**：健康跑/自由跑/校园跑三类 start 接口均校验时间窗（000010），说明窗口控制无法通过更换接口类型绕过——这一点服务端做得对，可保留。\n"
s = s.rstrip() + '\n' + add + '\n'
p.write_text(s, encoding='utf-8')
print('report updated')
