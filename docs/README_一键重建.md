# 一键重建（bootstrap.py）

目标：在一台缺 key、缺签名、缺工具的机器上，用一条命令重新落地本项目全部能力。
自动化 95%，只有"点击类"动作需要用户配合。

## 快速开始

    cd sportrun
    sportrun bootstrap --check   # 先看缺什么（只读，不下载不修改）
    sportrun bootstrap           # 交互式一键重建

## bootstrap 自动完成的事

1. 检查/安装 Python 依赖：pycryptodome、requests、pefile、capstone；
2. 找 Node.js 22+；没有就自动下载官方便携版到 `work/node-*-win-x64/`；
3. 找 WMPFDebugger（Frida + CDP 调试器）；没有就自动从 GitHub 下载源码并 `npm install`；
4. 从本机微信缓存的小程序包里重新提取 `datakey / linekey / schoolkey`（不需要账号）；
5. 识别当前微信 WMPF 运行时版本，用 `tools/flue_universal.py` 自动生成 Frida 偏移配置；
6. 启动调试服务器（9421 / 62000 端口）；
7. 引导用户打开 SportRun 后，通过 CDP 调 `wx.login` → `/f/wx/authLogin` 换取新的 openid/userid；
8. 解包主包+跑步分包，重建 83 个接口注册表与文档；
9. 跑 `sportrun_api.py --smoke` 与 `sportrun_auto.py --check` 自检。

## 需要用户出手的"点击"动作

| 时机 | 动作 |
|---|---|
| 如果 PC 微信未登录 | 登录微信 |
| 本机没有小程序缓存包时 | 在微信里搜索并打开一次 SportRun（会自动下载包） |
| 启动调试器后 | 在小程序右上角菜单点"重新进入小程序"，让调试连接建立 |
| 每步提示 | 按回车继续 |

其余全部由脚本完成。

## 前提条件

- Windows x64、Windows 版微信 4.x（本项目实测 4.2.0.13 / WMPF 26073）；
- 能访问 GitHub（下载 WMPFDebugger）与 nodejs.org（下载 Node）；网络受限时先运行 `sportrun tor provision`，后续安装流量可使用已验证 Tor SOCKS5；
- 杀毒软件可能拦截 Frida 注入，需自行放行；
- 只在本人账号/自有环境使用。

## 失败时的常见原因

| 现象 | 原因/处理 |
|---|---|
| `WMPFDebugger 下载失败` | 无法访问 GitHub；挂代理或手动把 WMPFDebugger 解压到 `work/WMPFDebugger-main` |
| `偏移生成失败` | 微信 WMPF 版本太新且脚本规则未覆盖；需要按 WMPFDebugger 的 ADAPTATION 手工适配 |
| `获取 wx.login code 失败` | 小程序没打开/调试器没 attach；在小程序菜单点"重新进入小程序"后重试 |
| `用户未注册/000009` | openid 没换到或账号问题，重跑 `sportrun creds` |
| `000016 环境异常` | UA 被风控；修改 `config/sportrun.json` 的 `ua` 为更新的安卓微信 UA |

## 重建后验证

    sportrun api smoke     # 34 个只读接口全绿
    sportrun run check     # 时间窗/进度/跑道配置正常
    sportrun verify baseline  # 记录基线
