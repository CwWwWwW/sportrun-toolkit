# 隐私与痕迹最小化（PRIVACY & TRACES）

> 目标：让本工具在本机尽量少留、留得安全；同时明确哪些痕迹在服务端/学校侧必然存在、无法由客户端消除。

## 一、本机痕迹清单与处置

| 痕迹 | 位置 | 处置 |
|---|---|---|
| 账号 openid/userid、签名 key | config/sportrun.json | 仅存于私密仓库；`sportrun privacy --harden` 收紧 ACL；身份输出默认完整显示（部分命令可加 `--mask` 打码），日志自动脱敏 |
| 运行日志（含接口返回） | work/*.log | 自动脱敏（openid/userid/sign/32 位 key 打码）；超 2MB 自动轮转；`sportrun privacy --scrub --days 14` 清理 |
| 跑前/跑后快照 | work/verify_result.json | 只含次数/里程，无身份字段；随 work/ 一起 gitignore |
| 计划任务 | Windows 任务计划 | 两个任务仅调用本地脚本，不含凭据；不需要可 `schtasks /Delete` |
| 剪贴板 | 系统剪贴板 | wx.login 一次性 code 用后自动清空（`sportrun privacy --clipboard`） |
| PowerShell/终端历史 | 用户命令历史 | 不要把 openid/key 直接写在命令行里；用 config 文件与 `sportrun` 命令 |
| 调试器日志 | work/WMPFDebugger-main、bootstrap_debugger.log | 属于 work/，gitignored；可整目录删除 |

## 二、请求侧一致性（避免自己制造异常指纹）

- **固定一个真实机型档案**：brand/model/UA 必须互相匹配（例如 Xiaomi M2012K11AC + Android 13 + 微信 8.0.47 UA），不要一次一个样；随机换机型反而是最明显的异常特征。
- **UA 与平台一致**：必须带 `MiniProgramEnv/android`；绝不能出现 `MiniProgramEnv/Windows`（服务端会判定 000016 环境异常）。
- **请求节奏贴近真实 App**：一次健康跑 = getRunLine → startRun → 4 次 runPunchCard（间隔数分钟）→ stopRun；不要连续调 startRun、不要批量枚举接口。
- **时间窗内操作**：健康跑 08:30-21:00，晨跑 07:00-08:00；非窗口调用只会留下无意义的失败请求记录。
- **每账号每天一次有效健康跑**；重复调用不会增加有效次数，只会让服务端日志里出现异常频率。
- 本机代理端口：业务请求只经用户指定的 `127.0.0.1:<端口>`，端口、租约或出口验证失败时阻断且不回退业务直连；代理 `setup`/`test` 的出口探测本身仍包含普通路径直连第三方 IP 回显。上游代理节点可见目标域名和流量元数据，但 HTTPS 请求体仍由 TLS 保护。

## 三、无法消除的服务端痕迹（如实说明）

以下记录由 SportRun 服务端/学校产生，客户端**无法混淆或删除**，也不应尝试删除（属于破坏审计/违规）：

1. 每次 `/f/api/*` 请求：来源 IP、时间、UA、openid/userid、请求参数与签名；
2. WeChat `wx.login` 产生的登录 code 与换取 openid 的记录（微信侧）；
3. 跑步记录本身：起终点、打卡点、里程、配速、判定结果；
4. 晨跑刷卡的校园卡记录（值班教师手持机上传，学校侧持有）；
5. 学校侧如有摄像头、督查、现场核验，也会形成独立记录。

本模块只做**本地数据最小化 + 请求一致性**，不提供、也不主张任何对抗服务端审计/删除记录的手段。

## 四、常用命令

    sportrun privacy --check       # 检查配置 ACL、日志规模、UA/机型一致性
    sportrun privacy --harden      # 收紧 config/sportrun.json 的 ACL（仅当前用户可访问）
    sportrun privacy --scrub       # 脱敏 work/ 日志并清理 14 天前的归档
    sportrun privacy --clipboard   # 清空剪贴板（wx.login code 用后）

## 五、使用纪律（比技术更重要）

- 只在本人账号、授权环境使用；不读取他人数据、不做破坏性测试；
- 私密仓库不外传；凭据泄露后按 SECURITY.md 的流程重建；
- 任何承诺“绝对不留痕/绝对查不到”的说法都是不可信的——服务端日志天然存在，能做的只是**少留、脱敏、保持一致**。
