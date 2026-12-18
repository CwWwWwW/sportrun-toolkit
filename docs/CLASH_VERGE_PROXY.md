# Clash Verge 逆向与本机转发接口分析

## 结论

不建议在项目里再造一个监听端口的转发代理。Clash Verge 自带的 `verge-mihomo` 已经提供混合代理端口，它同时支持 HTTP CONNECT 和 SOCKS；额外端口会扩大本机暴露面，也会产生两层转发和两套故障状态。

项目现在使用一个进程内适配层 `sportrun.proxy_bridge`：只读查询 Verge/Mihomo 的 Windows 命名管道，取得当前 `mixed-port`，再把该端口作为标准 `requests`/`urllib` 代理交给 API、runner、bootstrap、设备解析和其他维护命令。

## REA 与本机运行证据

- Clash Verge：`D:\clashverge\clash-verge.exe`，PE x86-64，版本 2.4.2，SHA-256 `73975ac7307f24fb2bd18a199e6e4d572715179b0326df1f67c3cb95b49a8887`。
- 代理核心：`D:\clashverge\verge-mihomo.exe`，PE x86-64，SHA-256 `4cb475b76a8348758515adaa3db983c7a8aef9603c3c36f7d2056c7e8a3a6370`。
- 运行命令行：由 Clash Verge 以 sidecar 方式启动，参数包含配置目录 `-d` 和运行时配置 `-f`。
- 运行时控制通道：`\\.\pipe\verge-mihomo`。外部 HTTP controller 当前为空/禁用；Verge 设置 `enable_external_controller=false`。
- 命名管道只读 `GET /configs` 返回：`mode=rule`、`mixed-port=7897`、`redir-port=7892`、`allow-lan=false`。
- 命名管道只读 `GET /version` 返回 Mihomo `v1.19.13`。
- 本机 `127.0.0.1:7897` 可完成 HTTPS CONNECT；当前系统直连测试被远端重置，而经 7897 的出口测试返回 HTTP 200。
- 不启用 TUN，不读取或输出订阅地址、controller secret、节点凭据、代理规则或节点列表。

REA 证据包：`D:\sportrun-rea-analysis\evidence\clashverge-rea-evidence.json`；脱敏运行时观测：`D:\sportrun-rea-analysis\evidence\clashverge-runtime-sanitized.json`。

## 转发接口设计

优先级固定为：

1. `config/sportrun.json` 的显式 `proxies`：只走这一项，保持账号出口 IP 稳定，不静默切换。
2. `SPORTRUN_PROXY_URL`：显式环境覆盖，例如 `http://127.0.0.1:7897`。
3. Clash Verge 命名管道：自动读取当前 mixed/HTTP/SOCKS 端口，端口变化无需改配置。
4. 常见回环端口兜底：`7897/7890/7891`。
5. 确定性直连：传入空代理字符串，禁用系统/环境代理，避免“以为直连但实际仍走系统代理”。

`redir-port=7892` 是透明重定向端口，不是一个可由 `requests` 直接使用的 HTTP 代理，因此适配层不会误把它当作 HTTP 代理。

项目调用面：

- `proxy_bridge.request_proxy_candidates(cfg)`：返回按顺序尝试的 `requests` 代理映射。
- `proxy_bridge.primary_request_proxies(cfg)`：返回唯一当前路由，供不能切换出口的设备解析请求使用。
- `proxy_bridge.request(method, url, cfg=..., ...)`：经过当前接口发一个请求。
- `proxy_bridge.status(cfg)`：返回脱敏后的显式配置、Clash 发现结果和生效路由。
- `sportrun proxy status [--json]`：查看转发接口。
- `sportrun proxy test [--json]`：经当前路由访问无内容 IP 测试页，只输出出口哈希。

## 安全边界

- 不写 Clash Verge 配置，不切换 mode，不切换节点，不调用写接口。
- 不开放新的 TCP 监听端口；使用 Mihomo 已绑定的 `127.0.0.1` mixed 端口。
- 命名管道只执行 `GET /configs` 和 `GET /version`，仅保留端口、模式、版本、allow-lan 等白名单字段。
- 代理 URL 中的用户名和密码在状态输出中会被去除。
- 显式项目代理优先；它不可用时状态会报错，不会偷偷改用另一个出口 IP。

## 限制

- 当前模式是 `rule`，最终节点由 Clash 的规则和分组决定；项目不修改规则，也不承诺请求必然使用某个国家或节点。
- 命名管道只证明端口与配置状态；实际出口可用性由 `sportrun proxy test` 和业务请求验证。
- 如果未来 Clash Verge 更改管道名、端口结构或使用其他内核，优先通过 `SPORTRUN_CLASH_PIPE` 或 `SPORTRUN_PROXY_URL` 覆盖，再更新适配层。
