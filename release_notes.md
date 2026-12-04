## SportRun 控制台 v0.2.2（P2 收尾版）

### 本次修复的 P2 项
- API 冒烟增加 120 秒总预算，避免网络慢时长时间卡住；
- verify --watch 增加断线/异常提示与心跳，Ctrl+C 友好退出；
- GUI 新增“取消当前任务”：可取消健康跑/晨跑值守等长任务，任务状态显示已取消并触发自动 stopRun 清理；
- GUI 任务结果返回截断（>20KB 显示 preview），避免 /api/job 过大；
- 浏览器端口占用时自动尝试 8765-8794，全部占用给出可读错误；
- windowed exe 的 gui.log 增加 5MB×3 轮转，避免无限增长；
- 浏览器页面增加 CSP、Referrer-Policy 安全头；
- bootstrap：随包 tools 脚本、frozen 下用进程内/runpy 执行；WMPFDebugger 压缩包增加 pin SHA256 校验；
- 审计链升级为 HMAC-SHA256（work/.audit.key），兼容旧 SHA256 事件；
- 计划任务安装改为 WakeToRun + StartWhenAvailable（唤醒/错过补跑），并支持 -DryRun；
- 路径支持 SPORTRUN_ROOT 环境变量覆盖，便携/只读场景更可控；
- 无打卡点时合成轨迹至少生成 2 个点；runner 代理字符串自动解析；
- 构建脚本校验版本一致性并扫描发布包中开发机绝对路径。

### 验证
- pytest：96 passed；ruff：All checks passed；
- GUI 14 个动作真实测试全部 done；长任务 morning_watch 实测取消成功（cancelled）；
- API 冒烟 34 接口 all_ok；doctor 全就绪；审计链（HMAC）校验通过；
- 绿色 exe 页面/状态/bootstrap_check 实测通过。

### 说明
- 剩余仅为 P3 级改进与业务限制（服务端限制、刷卡、签名证书等），见 docs/已知剩余风险与待办.md。
