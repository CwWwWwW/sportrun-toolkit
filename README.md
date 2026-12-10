# SportRun Toolkit

> 微信小程序 **SportRun（思博特）** 安全测试与自动化工具链
> 面向授权测试/自有账号环境：接口注册表、签名算法复现、跑步数据自动化、一键环境重建。

## 它能做什么

- **83 个 /f/api 接口全量注册**（签名 key/字段、参数、验证状态、危险标记）
- **34 个只读接口实测可用**（sportrun api --smoke 全绿）
- **健康跑自动提交**：getRunLine → startRun → 4 个打卡点 → stopRun，1.5km / 可配置配速
- **晨跑混合流程**：用户现场刷卡（不可伪造）后，脚本在 30 分钟有效期内自动完成跑步
- **凭据/key 自动恢复**：从本机小程序包重新提取签名 key；通过调试协议重新拿 openid/userid
- **兼容性体检**：sportrun doctor 检查微信版本/WMPF 运行时/偏移配置/小程序缓存/凭据/注册表/计划任务，更新后先跑它
- **一键重建**：缺环境/缺 key/缺工具时 sportrun bootstrap 自动补齐，点击类动作交给用户
- **账号数据库**：一个主库 + 多个独立分库，完整增删改查/转移/迁移（sportrun db）

## 快速部署（两种方式）

**方式一：绿色版（下载即用）**

1. Releases 下载 `sportrun-win-x64-v0.3.1.zip`；
2. 解压，双击 `sportrun.exe`，自动打开本地控制台；
3. 运行 `sportrun detect` 检测环境，缺项运行 `sportrun repair`。

**方式二：源码方式**

    git clone https://github.com/CwWwWwW/sportrun-toolkit.git
    cd sportrun-toolkit
    install.cmd
    sportrun detect     # 全部检测

完整说明见 [部署指南](docs/部署指南.md)。

## 账号数据库怎么调用

数据库文件在程序目录的 `data/db/master.sqlite3`（首次运行自动创建），所有操作都用 `sportrun db`：

```bat
:: 源码/已加入 PATH
sportrun db --help          :: 看全部子命令
sportrun db init            :: 创建主库并首次迁移
sportrun db info            :: 主库/分库概览
sportrun db subdbs          :: 列出全部分库
sportrun db list            :: 列出账号（默认打码）
sportrun db list --show-secret
sportrun db show --account previous-p9fTPo
sportrun db check           :: 一致性检查
```

```bat
:: 绿色版先进入解压目录
cd /d D:\sportrun
sportrun.exe db --help
sportrun.exe db info
```

常用写操作：

```bat
sportrun db set --account wechat-t4fWwk --field alias=新别名 --field status.enabled=0
sportrun db create --name 新分库
sportrun db rename --old 新分库 --new 新分库2
sportrun db transfer --account previous-p9fTPo --from previous-p9fTPo --to 新分库2
sportrun db export --out data/backup.json
sportrun db import-json --in data/backup.json
sportrun db query --db master --sql "SELECT openid,alias,enabled FROM accounts"
sportrun db active --account wechat-t4fWwk
```

如果 `sportrun` 不在 PATH：源码版在仓库根目录用 `python -m sportrun.cli db ...`；绿色版用同目录 `sportrun.exe db ...`。完整说明：[docs/数据库.md](docs/数据库.md)。


## 快速开始（日常只需一条命令）

    # 安装（可编辑模式）
    python -m pip install -e ".[dev,tools]"

    # 首次：配置向导（只问校区/配速/里程，回车即默认）
    sportrun init

    # 日常：一条命令自动判断窗口并执行（晨跑/健康跑/等待）
    sportrun
    sportrun --wait   # 可选：窗口还远也值守等待（挂机）

    # 状态 / 引导
    sportrun status
    sportrun guide
    sportrun doctor      # 微信/WMPF/小程序更新后先跑这个

    # 进阶（可选，功能全部保留）
    sportrun run --check          # 时间窗/学期进度/跑道配置
    sportrun api --smoke          # 34 个只读接口自检

    # 一键重建（缺 key/调试器/凭据时）
    sportrun bootstrap --check
    sportrun bootstrap

    # 健康跑（时间窗 周一至五 08:30-21:00，上川路校区）
    sportrun run --run --campus shangchuan --pace 6:00 --km 1.52

    # 晨跑值守（需用户 07:00-07:30 现场刷卡）
    sportrun morning --watch

    # 结果核对
    sportrun verify --baseline
    sportrun verify --compare

    # 账号数据库与多账号执行
    sportrun repair     # 全部修复

    # 换账号 / 多账号管理
    sportrun account show
    sportrun account set --openid ... --userid ... --name test-a

    # 本地隐私/痕迹检查与加固
    sportrun privacy --check
    sportrun privacy --harden
    sportrun privacy --scrub

    # 设备指纹一致性 / 审计链 / 可见指纹报告 / 痕迹清理
    sportrun opsec --check
    sportrun opsec --fix-profile
    sportrun opsec --audit-verify
    sportrun opsec --trace
    sportrun opsec --purge --remove-tasks

## 文档

| 文档 | 内容 |
|---|---|
| [方案说明](docs/README_方案说明.md) | 完整技术方案、环境检测绕过、接口/签名分析 |
| [接口清单](docs/接口清单.md) | 83 个接口表格（签名/参数/验证状态） |
| [安全测试报告](docs/安全测试报告.md) | 漏洞发现与修复建议（SR-01~SR-06） |
| [一键重建](docs/README_一键重建.md) | 新机器从零重建 |
| [架构说明](docs/ARCHITECTURE.md) | 目录结构、数据流、模块职责 |
| [实验数据模板](docs/实验数据模板.json) | 批量接口测试数据格式 |
| [使用引导](docs/USAGE.md) | 一键命令、账号数据库、检测/修复、多账号执行、排障 |
| [服务端可见内容](docs/SERVER_VISIBLE.md) | 证据版：服务端实际收到的请求/字段/可关联信息与已知差异 |
| [隐私与痕迹](docs/PRIVACY_AND_TRACES.md) | 本机痕迹最小化、请求一致性、服务端不可消除痕迹说明 |
| [OPSEC 矩阵](docs/OPSEC_MATRIX.md) | 每个阶段的痕迹清单、处置方式、不可消除项 |

## 目录速览

    src/sportrun/      核心包（cli/api/runner/morning/verify/bootstrap/keys/credentials/wxapkg）
    config/            配置（sportrun.json 含测试凭据与签名 key，仅私密仓库）
    data/              83 接口注册表与提取结果
    docs/              方案、报告、接口文档
    scripts/           Windows 计划任务入口
    tools/             逆向/分析脚本（flue 偏移生成、接口提取、CDP 脚本）
    tests/             pytest 离线测试

## 环境要求

- Windows 10/11 x64、微信 4.x（实测 4.2.0.13 / WMPF 26073）
- Python 3.10+；Node.js 22+（bootstrap 可自动下载便携版）
- 网络可访问 GitHub（下载 WMPFDebugger）与 nodejs.org
- 杀软可能拦截 Frida 注入，需自行放行

## 计划任务

    pwsh -NoProfile -File scripts/install_tasks.ps1

注册两个任务：
- SportRunAutoHealthRun：周一至五 09:05 健康跑兜底（当天已成功会跳过）
- SportRunAutoMorningRun：周二至五 06:58 晨跑值守（等用户刷卡后完成）

## 已知限制

- **晨跑刷卡无法软件伪造**：必须用户本人到田径场入口用手持机刷校园卡；
- 健康跑每天仅 1 次有效（服务端时间窗 08:30-21:00）；
- 服务端反作弊（配速/步频/轨迹一致性）不能保证 100% 通过；
- 使用虚拟定位/代跑违反学校规定，风险自负。

## 安全声明

本仓库为**私密仓库**，按项目要求包含测试账号凭据与客户端签名 key，请勿公开。详见 [SECURITY.md](SECURITY.md)。
仅用于本人账号/授权环境的安全测试，不得读取他人数据或进行破坏性操作。

## License

MIT（不含反编译的小程序源码与第三方二进制；WMPFDebugger 等第三方工具遵循其各自许可证）。