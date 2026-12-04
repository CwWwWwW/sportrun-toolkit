# 安全与凭据说明

- 本仓库为**私密仓库**，按项目要求包含测试账号凭据与 SportRun 客户端签名 key（`config/sportrun.json`）。
- 不要公开、不要转公开仓库、不要将仓库内容发到公共渠道。
- 泄露后的处置：
  1. `sportrun keys` 重新从本机小程序包提取签名 key（key 本身来自客户端，不依赖账号）；
  2. `sportrun creds` 重新获取 openid/userid（需要本机微信登录态 + WMPFDebugger）；
  3. 服务端如需处置，参见 `docs/安全测试报告.md` 的修复建议。
- 测试范围仅限本人账号/授权测试环境，不读取他人数据、不做破坏性操作。
- 本地痕迹最小化：sportrun privacy --check/--harden/--scrub/--clipboard，详见 docs/PRIVACY_AND_TRACES.md。
- OPSEC：sportrun opsec --check/--fix-profile/--audit-verify/--trace/--purge，详见 docs/OPSEC_MATRIX.md。
- 审计链（完整性提示，非密码学防篡改）：work/audit.jsonl 为 hash 链，opsec --audit-verify 可验证测试记录未被篡改。
- 一键卸载清理：scripts/uninstall.ps1（删计划任务 + work/）。
- 服务端访问日志/跑步记录/刷卡记录等审计痕迹天然存在，客户端无法也不应尝试删除或混淆；安全改进应从服务端侧落实。
