## SportRun Toolkit v0.3.1

### 行为调整
- 不再把“今日已完成”写入账号 status（移除 today_health / today_health_date / done_today 等状态键）；
- 重复跑步只做跳过，不登记状态；运行历史仍保留在 runs/account_daily 作为数据记录；
- `sportrun status` 不再显示 today_local；旧库中的 today_* 状态会在启动检查/`db check` 时自动清理；
- 重复提示改为“重复，跳过 / 重复（已有记录）”。

### 其他
- 继续保持 CLI-only、主库+分库、统一 detect/repair、多账号身份闸门；
- pytest 122 passed，ruff 全绿。
