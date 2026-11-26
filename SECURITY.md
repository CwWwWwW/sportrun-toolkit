# 安全与凭据说明

- 本仓库为**私密仓库**，按项目要求包含测试账号凭据与 SportRun 客户端签名 key（`config/sportrun.json`）。
- 不要公开、不要转公开仓库、不要将仓库内容发到公共渠道。
- 泄露后的处置：
  1. `sportrun keys` 重新从本机小程序包提取签名 key（key 本身来自客户端，不依赖账号）；
  2. `sportrun creds` 重新获取 openid/userid（需要本机微信登录态 + WMPFDebugger）；
  3. 服务端如需处置，参见 `docs/安全测试报告.md` 的修复建议。
- 测试范围仅限本人账号/授权测试环境，不读取他人数据、不做破坏性操作。
