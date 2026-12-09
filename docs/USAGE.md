# 使用引导（USAGE）

> 日常只需要一个命令：

    sportrun

> 它会自动判断时间窗、自动执行、自动隐藏本机痕迹、自动核对结果。

## 一、首次使用（只做一次）

    # 1. 安装（若还没装）
    python -m pip install -e .

    # 2. 配置向导（只问校区/配速/里程，回车即默认）
    sportrun init

    # 3. 自检
    sportrun status

如果 `sportrun init` 提示缺少凭据，按提示二选一：
- `sportrun bootstrap`：一键重建（依赖/调试器/key/openid 全自动，点几下小程序即可）
- `sportrun keys` + `sportrun creds`：只补签名 key / 只补 openid

## 二、日常使用（只有这一条）

    sportrun

自动逻辑：

| 当前时间 | 行为 |
|---|---|
| 周二至周五 07:00-08:00 | 进入晨跑流程：若未刷卡自动等待；检测到放行立即完成 1.5km |
| 周一至周五 08:30-21:00 | 立即完成一次健康跑 1.5km |
| 其他时间（距下个窗口 1 小时内） | 自动等待到窗口再执行（Ctrl+C 可退出） |
| 其他时间（距下个窗口超过 1 小时） | 打印下个窗口时间后退出，不阻塞终端；要立刻值守请用 sportrun --wait |

高级可选项（日常不需要）：

    sportrun --dry-run          只打印计划，不执行
    sportrun --now              不等待，立即尝试当前窗口
    sportrun --wait             窗口还远也开始值守等待（适合挂机）
    sportrun --campus wenxiang  临时换校区（默认读配置）

## 三、晨跑日只需要你刷一次卡

1. 周二至周五 07:00-07:30 到**上川路校区田径场入口**；
2. 用校园卡在值班教师手持机上刷一次；
3. 刷卡后 30 分钟内脚本自动完成 1.5km 晨跑；
4. 你只刷卡，不用跑、不用看电脑。

> 刷卡记录由学校侧产生，软件无法伪造；没有刷卡记录时晨跑不会被服务端放行。

## 四、查看状态与结果

    sportrun status              当前窗口/账号进度/审计链状态
    sportrun verify --compare    跑前跑后次数对比（有效次数 +1 = 成功）
    sportrun verify --baseline   记录当前基线
    sportrun api --smoke         34 个只读接口自检
    sportrun opsec --trace       查看服务端可见指纹与本机痕迹（真实出站 header）
    # 详细证据见 docs/SERVER_VISIBLE.md

## 四点半、网页版配置管理界面

    sportrun detect [target]     检测全部/指定对象（config/keys/creds/db/api/...）
    sportrun repair [target]     修复全部/指定对象（config/device/keys/creds/state/tasks/privacy/audit/db）
    sportrun db                  账号数据库（init/info/check/list/show/set/create/rename/transfer/import/export/query）
    sportrun multi               多账号集中遍历执行跑步任务（自动检测/指定/全部）

页面按分组**完整显示**所有配置（openid/userid/datakey/linekey/schoolkey 均不隐藏），
支持直接编辑保存、套用 10 个内置机型档案、添加/行内切换/删除多账号，并提供账号切换分步指南、最近切换记录，以及「服务端能看到什么」区块（真实出站 header、本次将发送字段、metersArray 样例、已验证校验、未知项与差异）。

## 四点半、换账号（多测试账号）

    sportrun account show                     查看当前账号（脱敏）
    sportrun account list                     列出已保存账号
    sportrun account set --openid 或 --userid --name 别名   保存并切换
    sportrun account use 别名                 切换到已保存账号
    sportrun account import accounts.json     批量导入
    sportrun account delete 别名              删除

换账号只影响本机 config/sportrun.json 的 openid/userid；多账号列表保存在 config/accounts.json（已 gitignore，不上传）；请只使用本人有权限的测试账号。
自动获取当前微信账号：sportrun creds

## 四点半、代理（proxies）的作用

- 连通性：直连被限制时通过代理正常访问 go.sportoa.com；
- 测试视角：用不同出口 IP 观察服务端风控（授权测试）；服务端看到的出口 IP 会变成代理 IP；
- 限制：普通 HTTPS 代理只看到目标域名/SNI，MITM 代理解密后能看到明文参数（含 openid/key），只能用可信代理；
- 不改变：openid/userid、UA、设备指纹、签名、服务端日志；
- 默认：留空=直连优先，失败自动尝试本机 Clash 127.0.0.1:7897；
- 显式配置后：只走配置的代理，代理不在线时自动任务会失败（计划任务运行时需保持代理可用）。

## 五、常见问题

| 现象 | 处理 |
|---|---|
| 提示缺少凭据 | `sportrun bootstrap`（一键）或 `sportrun keys` / `sportrun creds` |
| 000016 环境异常 | `sportrun opsec --check`，需要 android UA；`sportrun init` 可重新套用机型档案 |
| 000012 有未结束跑步 | 等待 10 分钟后重跑，脚本会自动回收残留记录 |
| 晨跑 startRun 被拒 | 确认 07:00-07:45 已刷卡；脚本每分钟重试到 07:45，可用日志确认 |
| 想彻底清除本机痕迹 | `sportrun opsec --purge`，或 `scripts/uninstall.ps1` |
| 审计链异常 | `sportrun opsec --audit-verify` 查看断点 |

## 六、隐身默认全开（无需参数）

- 输出/日志脱敏：openid、userid、sign、datakey/linekey 自动打码；
- 配置 ACL 仅当前用户可读；日志 2MB 自动轮转；
- 设备指纹一致性校验（brand/model/UA），`sportrun opsec --fix-profile` 一键统一；
- 哈希链审计：`work/audit.jsonl`，`sportrun opsec --audit-verify` 验证是否被篡改；
- 下载校验：Node 官方 SHA256、zip 解压后删除、npm/pip 关闭遥测缓存。

## 七、全部命令（功能一个不少）

    sportrun                   一键自动（推荐）
    sportrun init              初始化向导
    sportrun status            状态
    sportrun guide             本引导
    sportrun api ...           接口工具（smoke/registry/invoke/call/run-file）
    sportrun run ...           健康跑（check/run/auto/campus/pace/km/dry-run）
    sportrun morning ...       晨跑（watch/test/now）
    sportrun verify ...        结果核对（baseline/compare/watch）
    sportrun bootstrap ...     一键重建（check/skip-credentials）
    sportrun keys              重新提取签名 key
    sportrun creds             重新获取 openid/userid
    sportrun privacy ...       本机痕迹最小化（check/harden/scrub/clipboard）
    sportrun opsec ...         指纹/审计/清理/指纹报告

## 八、边界（安全测试必须知道）

服务端请求日志、微信登录记录、跑步记录、校园卡刷卡记录由对方/学校持有，
客户端无法也不应删除或混淆；本工具做的是**本机痕迹最小化 + 请求一致 + 如实报告**。

## 凭据自动同步（当前登录微信）

    sportrun creds              # 检测当前登录微信的 openid/userid；与 config 不同时自动切换，并把旧账号保留、新账号录入 accounts.json
    sportrun creds --detect     # 只检测并打印，不写任何文件
    sportrun creds --name 别名   # 同步时指定新账号别名
    sportrun creds --no-record  # 只更新 config，不写 accounts.json

前置条件：PC 微信已登录 + SportRun 小程序已打开 + WMPFDebugger 在线（62000 端口）。
失败时不会修改配置；成功后可用 `sportrun account list` 查看已录入账号，`sportrun account use 别名` 切回旧账号。

## 关于次数限制与“今日已跑步”

程序**没有内置“每天只能跑 N 次”的次数上限**，只有两层限制：

1. **本地防重复**：成功后把“今天已完成健康跑/晨跑”写入 work/sportrun_state.json，避免同一账号同一天重复跑；
2. **服务端规则**：健康跑同一时段只允许一次（startRun 返回 000005），晨跑必须在 07:00-07:45 刷卡——这些程序无法绕过。

> v0.2.4 起本地状态按 openid/userid **分账号隔离**；旧版无账号归属的今日状态会自动归档为 work/sportrun_state.legacy-YYYYMMDD.json，切换账号不会再继承上一账号的“今日已跑”。
> GUI「修复/重新部署 → 实时状态对照」新增「本地今日记录」；命令行 sportrun status 的 today_local 也可查看。