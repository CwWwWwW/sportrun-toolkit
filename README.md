# SportRun Toolkit

> 微信小程序 SportRun 授权环境安全测试与自动化工具链，仅限本人账号使用。

![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

## 安装引导

运行 `install.cmd` 即可。

当前发布：[v0.6.0](https://github.com/CwWwWwW/sportrun-toolkit/releases/tag/v0.6.0)

- 源码版：Windows 10/11、Python 3.10+，在仓库根目录运行 `install.cmd`
- 绿色版：从 [Releases](https://github.com/CwWwWwW/sportrun-toolkit/releases/latest) 下载 Windows 包，解压到可写目录后双击 `sportrun.exe`
- 首次使用前请确认微信、WMPFDebugger 和本机代理已就绪；详见 [部署指南](docs/部署指南.md)

## 项目描述

微信小程序 SportRun 授权环境安全测试与自动化工具链，仅限本人账号使用。

> 使用目录：[首次使用](#1-首次使用) · [日常命令](#2-日常命令) · [文档索引](#3-文档索引) · [docs/README.md](docs/README.md)

本仓库用于**本人账号 / 已授权测试环境**：复现 SportRun 小程序的客户端接口，提供健康跑与晨跑自动化、canonical 账号与分组管理、设备目录解析、本机代理门禁、环境自检、隐私脱敏、审计链与接口自检。不得用于读取他人数据、代跑或破坏服务。

## 整体架构

```mermaid
flowchart LR
  CLI["CLI / 交互终端"] --> CFG["配置与路径"]
  CLI --> CORE["命令解析 / 门禁 / 状态"]
  CORE --> STORE[("canonical SQLite / storage")]
  CORE --> APP["application 规划 / 批处理"]
  CORE --> DEV["设备目录 / 解析"]
  CORE --> RUN["runner / morning / multi"]
  CORE --> DIAG["detect / repair / doctor / bootstrap"]
  DEV --> API["api / verify"]
  RUN --> API
  API --> PROXY["proxy_bridge 回环代理门禁"]
  PROXY --> SR[("SportRun 服务端")]
  PROXY -. "出口校验（直连对比）" .-> ECHO["第三方 IP echo"]
  CORE --> PRIV["privacy / redaction / opsec / audit"]
```

关键边界：

- **SportRun 业务请求只走本机回环代理**（`127.0.0.1:<port>`），不直连 SportRun 服务端。
- 代理门禁先通过第三方 IP echo 服务比较直连与代理出口，再经代理调用只读 `getHome`；同出口、TLS 失败、租约过期或服务验证失败均 fail closed。
- echo 探测直连的是第三方回声服务，不是 SportRun 服务端；`bootstrap` 对 GitHub/Node 安装资源的下载也属于安装通道，不是业务接口。
- 设备配置来自版本化设备目录，只接受目录选项与只读 `getHome` 验证；新账号解析完成前业务命令被阻止。
- `config/sportrun.json` 不保存账号凭据或签名 key；openid/userid 由 `creds` / `account` 流程获取，datakey/linekey/schoolkey 由 `keys` 从本地微信缓存提取。

## 使用目录

### 1. 首次使用

```powershell
sportrun                      # 启动交互界面；交互内命令不再写 sportrun 前缀
proxy setup --port 7897       # 输入本机代理端口并完成门禁验证
creds sync                    # 从当前微信同步凭据；新账号会进入设备解析门禁
db init                       # 创建 canonical 单库并显式导入旧配置
device resolve --account 别名 # 通过目录选项树验证设备；getHome 000000 后生效
detect                        # 只读体检
run check                     # 查看时间窗和规则
```

设备解析前，`run/morning/multi/verify/api/net/auto/status` 等业务命令会被门禁阻止。

### 2. 日常命令

| 场景 | 命令 |
|---|---|
| 环境诊断 / 修复 | `detect` / `repair --yes` / `doctor` / `bootstrap check` |
| 账号数据库 | `db info` / `db list` / `db show --account 别名` / `db verify` |
| 逻辑分组 | `group list` / `group show` / `group create/add/move` |
| 账号生命周期 | `account list` / `account show` / `account discover` / `account use` |
| 设备门禁 | `device list` / `device show` / `device resolve` / `device use` / `device catalog list` |
| 本机代理 | `proxy setup` / `proxy test` / `proxy status` |
| 跑步 | `run check` / `run start` / `auto` / `morning` / `multi plan` |
| 记录核对 | `status` / `verify compare` |
| 接口自检 | `api smoke` / `api registry` / `api invoke getHome` |
| 隐私与审计 | `privacy check` / `opsec check` / `opsec verify` / `trace` |
| 帮助 | `help` / `help <命令>` / `flows` / `guide` |

完整命令、参数、退出码与旧写法兼容见 [CLI 参考](docs/CLI.md)；日常流程见 [使用手册](docs/USAGE.md)。

### 3. 文档索引

详细文档统一从 [docs/README.md](docs/README.md) 进入：

| 主题 | 文档 |
|---|---|
| 入门与安装 | [文档索引](docs/README.md)、[使用手册](docs/USAGE.md)、[CLI 参考](docs/CLI.md)、[部署指南](docs/部署指南.md) |
| 架构与数据 | [架构说明](docs/ARCHITECTURE.md)、[账号与设备架构](docs/ACCOUNT_ARCHITECTURE.md)、[数据库](docs/数据库.md)、[设备目录来源](src/sportrun/device_catalog/SOURCES.md) |
| 隐私与安全 | [隐私与痕迹](docs/PRIVACY_AND_TRACES.md)、[OPSEC 矩阵](docs/OPSEC_MATRIX.md)、[SECURITY.md](SECURITY.md) |

## 安全与使用边界

- 仅限本人账号或已获授权的测试环境，风险自担；不得读取他人数据、代跑或破坏服务。
- 晨跑需本人现场刷卡；软件不能伪造刷卡，健康跑同时间窗通常仅一次有效。
- 跨账号执行需要人工把 PC 微信切到目标账号，程序不会自动切换微信登录。
- 本仓库不包含真实账号凭据和签名 key；请勿把本地 `config/sportrun.json`、数据库或测试产物提交到公开仓库。
- 服务端反作弊不保证 100% 通过；虚拟定位、代跑违反学校规定。
- 安全披露见 [SECURITY.md](SECURITY.md)；许可证见 [LICENSE](LICENSE)；第三方组件见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 开发

```powershell
python -m pip install -e ".[dev,tools]"
pytest
ruff check src tests
```

当前离线测试覆盖配置与路径、CLI/交互、SQLite 存储、应用规则、设备目录与解析、代理门禁、隐私脱敏、审计链与打包边界；真实服务端验证需在本机准备代理、微信/WMPF 环境和有效账号后执行。
