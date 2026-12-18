# 项目自有 Tor 转发接口

## 目标与保证

SportRun 业务请求在默认配置 `require_tor=true` 下只允许经过项目自有 Tor SOCKS5。它不读取任何外部代理客户端配置，也不依赖外部代理选择组；Tor 失败时不会回退到旧代理或直连。

运行时目录为 `work/tor/`，被 `.gitignore` 排除并可按目录迁移：

```text
work/tor/
  tor/                  Tor 15.0.26 Expert Bundle 可执行文件与 PT
  data/                 geoip/geoip6、Tor 状态和本地 control cookie
  torrc                 项目生成并锁定哈希的配置
  state.json            PID、端口、transport、验证国家和期限
  tor.log / tor-stdout.log
```

## Expert Bundle 来源与校验

- Tor Browser/Expert Bundle 版本：`15.0.26`
- 官方上游：`https://dist.torproject.org/torbrowser/15.0.26/tor-expert-bundle-windows-x86_64-15.0.26.tar.gz`
- 可用镜像：`https://github.com/nefarius/TorSharp.Mirror/releases/latest/download/tor-expert-bundle-windows-x86_64-15.0.26.tar.gz`
- 固定 SHA-256：`c1988c701de2f24f7d098d1d6d7f507b58f27740d097f29c246e0524d639b252`
- 当前 Tor daemon：`0.4.9.14`

TorSharp.Mirror 每晚从官方地址同步并声明使用官方 SHA-256 校验。本项目下载后再次本地计算 SHA-256，不匹配立即拒绝；只安全解包 `tor/` 与 `data/`。

## 网络接口与严格校验

- SOCKS5：`socks5h://127.0.0.1:19050`，域名在 Tor exit 侧解析。
- Control：`127.0.0.1:19051`，使用随机 32 字节 cookie；不开放外部 controller。
- 业务请求前校验 `tor.exe`/torrc 哈希、bootstrap 100%、`circuit-established=1`、端口监听、30 分钟 GeoIP 验证期限。
- torrc 固定 `ExcludeExitNodes {cn},{hk},{mo},{tw}`。`tor verify` 再通过 SOCKS 实际读取出口国家，`CN/HK/MO/TW` 或无法确认均拒绝。
- 任一条件不满足抛出 `TorBridgeError`，调用方在发送 HTTP 请求前失败。

## 连接方式

`tor provision --transport auto` 依次尝试：

1. direct Tor；
2. WebTunnel（lyrebird）；
3. Snowflake（lyrebird）；
4. obfs4（lyrebird）。

本机实测：直连 Tor 只能到 5%；obfs4 bridge TCP 被阻断；Snowflake 能联系 broker/peer，但 WebRTC DataChannel.OnOpen 持续超时；WebTunnel 可正常 bootstrap 100%，并通过 GeoIP 得到非禁行国家。项目最终状态使用 WebTunnel。

WebTunnel 公共 bridge 池会轮换，项目可从 provision 更新列表；迁移时保留 `work/tor` 可继续使用已导入的 bundle/config/data。

## 命令接口

```text
sportrun tor provision [--bundle 文件] [--transport auto|direct|obfs4|webtunnel|snowflake] [--json]
sportrun tor start [--json]
sportrun tor stop [--json]
sportrun tor verify [--json]
sportrun tor status [--json]
sportrun tor test [--json]
```

`status` 只输出 transport、bootstrap、Tor daemon 版本、bundle 哈希、出口国家、验证期限和端口，不输出原始 IP、cookie 或 system Tor 状态。`test` 只输出国家码、出口哈希和 HTTP 状态。

## 已知服务端限制

WebTunnel/Tor 自身可以访问普通公网 HTTPS，出口已验证；但对 `go.sportoa.com` 与目标 IP `43.140.151.79:443` 的只读探测从 10 个有效 Tor exit 国家（US/DE/NL/FR/SG/JP/KR/AU/CH/SE）均发生 CONNECT 超时，而普通海外代理能访问同一个 URL。同一 circuit 能连接 Cloudflare、Microsoft、Example，却不能连接百度、QQ、阿里云和 SportRun。

该对照说明问题不是 SportRun 应用层单站拒绝 Tor，也不是本地 Tor/DNS：更符合中国大陆入口网络/云边界对 Tor exit 连接的整体丢弃。客户端无法继续区分 GFW、国内 ISP 或腾讯云入口，需要境内侧抓包或防火墙日志。因为不同国家的 Tor exit 都出现同一现象，继续遍历国家无法解决；项目不会为了绕过这一限制而回退直连。
