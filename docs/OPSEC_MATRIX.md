# OPSEC 矩阵：每个阶段会产生什么痕迹、本工具怎么处理

> 定位：这是**安全测试工具的本地数据面加固 + 服务端可见指纹梳理**，不是"反取证"。
> 服务端审计日志、跑步记录、刷卡记录、微信登录记录属于对方/第三方系统，客户端不能也不应篡改。

## 阶段 × 痕迹 × 处置

| 阶段 | 本机/第三方可能留下的痕迹 | 本工具处置 | 不可消除（需在服务端/流程侧改进） |
|---|---|---|---|
| 1. 下载依赖（Node/WMPFDebugger） | 目标站访问日志、DNS、npm registry 请求、下载的 zip | SHA256 校验（Node 官方 SHASUMS256.txt）、npm 关闭 fund/audit/update-notifier、pip 关闭缓存、解压后删除 zip、下载哈希写入防篡改审计链 | GitHub/nodejs.org 服务器日志、CDN 日志、本机网络设备日志 |
| 2. 调试器注入 | Frida helper 进程/模块、9421/62000 监听、WeChat 模块加载记录、EDR 告警 | 仅绑定 127.0.0.1，测试后关闭进程；不在仓库保存调试日志；work/ 可整体 purge | WeChat 侧模块加载痕迹、杀软/EDR 日志、Windows 事件日志 |
| 3. 小程序包获取 | 微信下载缓存、`applet/packages/...` 文件、磁盘写入 | 只读缓存、不修改原始包、不提交到仓库（gitignore） | 微信 CDN/账号下载记录 |
| 4. wx.login / 换 openid | 微信侧登录 code 记录、服务端 authLogin 请求日志 | code 只用一次；换完清空剪贴板；日志脱敏 | 微信登录审计、服务端 authLogin 日志（openid/IP/时间） |
| 5. 接口调用（跑步） | 服务端：IP、时间、UA、openid/userid、参数、签名、返回码；跑步记录、判定结果 | 固定一套真实机型档案（brand/model/UA 一致）、只在时间窗内操作、每次跑步只发 App 正常请求序列、默认脱敏输出 | 服务端访问日志、跑步记录、风控判定结果 |
| 6. 本机数据 | config 凭据/key、work 日志、状态文件、审计文件 | config ACL 收紧（仅当前用户 F）、日志实时脱敏、2MB 轮转、`privacy --scrub` 清理、`opsec --purge` 清 work | 磁盘取证/备份/云同步可能留有历史副本（需自行关闭同步盘） |
| 7. 计划任务 | Windows TaskScheduler 任务条目、Operational 日志、cmd 进程命令行 | 仅两个本地任务，不含明文凭据；`scripts/uninstall.ps1` 一键移除 | Windows 事件日志（TaskScheduler/安全日志） |
| 8. 证据/报告 | 报告文件、截图、`work/audit.jsonl` | 报告脱敏；审计链 hash 校验（`opsec --audit-verify`）保证测试记录可验证、未被篡改 | 报告外发渠道（邮件/IM）的副本 |
| 9. 卸载清理 | 上述全部本地痕迹 | `scripts/uninstall.ps1`：删任务 + 清 work；`--All` 清整个 work | 外部系统上的痕迹不可由本机删除 |

## 方案核心：一致性 > 随机化

- 对服务端来说，**同一个人用同一台手机每天跑步**才是正常样本；
- 随机换品牌/UA/机型/请求节奏反而制造异常聚类，是最容易被风控抓的特征；
- 因此本工具固定一个 profile（`opsec --fix-profile` 一键统一 brand/model/UA），
  每次请求的头部、顺序、时间窗保持稳定一致。

## 明确不做的部分

- 不删除/篡改服务端、微信、学校的任何日志或记录；
- 不做 IP 伪造对抗、不做验证码/人脸对抗、不伪造刷卡记录；
- 不承诺"绝对查不到"——服务端日志天然存在，能做的只是**少留、脱敏、一致，并如实报告**。
