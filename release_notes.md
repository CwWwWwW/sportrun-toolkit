## SportRun 控制台 v0.2.1（审计修复版）

### 修复（本次代码审计 + 真实测试）
- GUI 按钮全部可用：修复 keys/creds/bootstrap/verify 的 main(argv) 签名不匹配；14 个按钮真机实测全部 done；
- 健康跑安全：startRun 前预检 Node/CDP/wx.login，失败不启动；跨进程运行锁；异常/中断自动 stopRun 清理残留；
- 晨跑：刷卡未放行时改为 60 秒重试（不再无 sleep 紧密重试）；默认校区/配速/里程读配置；--test 不再 startRun；
- 时长规划：严格按分钟解释服务端 min/max 并取配速窗口交集；里程采用服务端 mileageTarget 下限；
- 配置/状态/账号文件原子写 + 锁；审计链并发加锁；Web Host 校验/Content-Length 校验/CSRF 保持；
- bootstrap：固定 commit 解压目录改名适配、不再回退 main 分支、绿色版跳过 pip 并给源码版指引；
- cdp_wxlogin.js 去掉开发机绝对路径（优先 WMPFDebugger ws / Node 内置 WebSocket），绿色版 stopRun 取 code 可用；
- 发布工程化：Python 构建脚本（单一版本源）、trajectory_template/LICENSE/THIRD_PARTY/SHA256SUMS 随包、data 仅保留运行必需文件；
- 清理一次性 tools 脚本 165 个；文档/测试中的真实凭据替换为占位符；截图改用演示数据。

### 真实测试记录
- 14 个 GUI 动作按钮：全部 done（status_live/run_check/doctor/update_check/api_smoke/privacy_check/opsec_check/audit_verify/trace/bootstrap_check/verify_baseline/verify_compare/diagnose_all/fix_all）；
- API 只读冒烟：34 接口 all_ok=True；doctor 全就绪；audit 链 168 事件校验通过；
- 健康跑真机预检：Node/CDP/wx.login 通过；因当日已完成，startRun 返回 000005（服务端限制），程序安全退出、无残留；
- 绿色 exe：GUI 页面/状态/bootstrap_check 在无 Python 环境实测通过；
- pytest：91 passed；ruff：All checks passed。

### 部署
下载 `sportrun-win-x64-v0.2.1.zip` → 解压到可写目录 → 双击 sportrun.exe。详见 docs/部署指南.md。
