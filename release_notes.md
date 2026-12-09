## SportRun 控制台 v0.2.4

### 修复：切换账号后仍显示“今日已跑步”
- 根因：本地每日状态 work/sportrun_state.json 只按日期记录，不区分 openid/userid；换号后旧账号的“今日完成”标记仍会阻止新账号。
- 修复：本地状态改为按 openid/userid 分账号隔离；
- 旧版无账号归属的状态自动归档为 work/sportrun_state.legacy-YYYYMMDD.json，并清空当前状态（不会误删记录，只是解除误判）；
- GUI「实时状态对照」新增「本地今日记录」；sportrun status 增加 today_local；
- 明确说明：程序没有内置每日次数上限；服务端限制（同时段健康跑一次 000005、晨跑刷卡）仍存在。

### 其他
- 新增 3 个状态隔离测试；总计 104 passed，ruff 全过；
- 凭据自动同步功能保持（sportrun creds / GUI 按钮）。
