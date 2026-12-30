# 凭据与签名 key 的失效与恢复

## 1. 哪些会过期

| 数据 | 会不会过期 | 说明 |
|---|---|---|
| datakey / linekey（签名 key） | 不会自然过期，但**小程序更新后可能变** | 写死在 wxapkg 客户端代码里，厂商发新版本才可能改 |
| openid / userid | 基本永久（同一微信号 + 同一 AppID 不变） | 换微信号、账号被重置/注销、厂商迁移才会变 |
| PC 微信 UA | 不会过期，但服务端风控升级可能失效 | 需要时可改 UA 或换更真实的机型串 |
| 登录态 token | 不存在（接口靠 openid/userid，无 token） | 这也是该系统的安全问题 |

## 2. 签名 key 变了怎么找回

前提：PC 微信能打开过 SportRun（会自动从微信 CDN 下载最新小程序包到本地缓存）。

    cd sportrun
    python tools/refresh_keys.py

脚本会自动：在 `%APPDATA%/Tencent/xwechat/radium/users/*/applet/packages/wx38e861eeabefe867/<版本>/`
找到最新的 `__APP__.wxapkg` 和 `_module-run_.wxapkg`，用 appid 解密、解包，重新提取
`datakey`、`linekey`、`schoolkey` 并更新 `sportrun_config.json`。

如果小程序还没下载新包：在 PC 微信里打开一次 SportRun（哪怕被环境检测拦截，包也会先下载）。

## 3. openid / userid 变了怎么找回

需要重新走一次"调试注入 + wx.login"流程，全部在本机完成：

1. 启动 WMPFDebugger（Frida + CDP）：

       cd sportrun/work/WMPFDebugger-main
       npx tsx src/index.ts

   看到 `[frida] script loaded, WMPF version: 26073` 和 `proxy server running on ws://localhost:62000` 即可。

2. 在 PC 微信里打开 SportRun 小程序（首次会下载包；不等页面加载完也可以）。

3. 新开一个终端执行：

       cd sportrun
       python tools/refresh_credentials.py

   脚本会通过 CDP 在 appservice 上下文里调用 `wx.login` 拿到一次性 code，
   再请求 `/f/wx/authLogin?code=` 换取 openid/userid 并写回 `sportrun_config.json`。

4. 验证：

       python sportrun_auto.py --check
       python sportrun_api.py --smoke

## 4. 服务端接口/签名规则整体变了

重新解包后跑一遍提取脚本即可重建注册表：

    python tools/dump_endpoints.py
    python tools/extract_api_spec.py
    python tools/build_registry.py
    python tools/gen_api_doc.py
    python sportrun_api.py --smoke

## 5. 日常健康检查

    python sportrun_verify.py            # 看有效次数/晨跑次数/时间窗
    python sportrun_api.py --smoke       # 34 个只读接口全绿说明 key/凭据/UA 都正常

若 `getHome` 返回 `000009 用户未注册`、`000016 环境异常` 或 `openid为空`，分别对应：凭据失效、UA/风控变化、openid 未登录。
