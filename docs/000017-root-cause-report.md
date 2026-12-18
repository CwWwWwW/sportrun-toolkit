# SportRun 000017 根因调查报告

> 调查日期：2026-12-12。范围：当前工作树（master + 未提交改动）。只读调查；未调用 startRun/stopRun 或任何变更接口。
>
> **2026-12-15 重大修订**：已取得同账号官方抓包，证明 `model` 来自 `wx.getSystemInfoSync()`，iOS 精确值为 `iPhone Air<iPhone18,4>`（brand=`iPhone`）；使用精确值 `getHome` 返回 000000。本文中“账号绑定 Xiaomi”“iPhone 未适配”等旧推断已被修订，最新分析见 `docs/HAR_2026-12-15_分析.md` 和本文第 10 节。
>
> **当前产品入口说明**：本文保留为逆向证据历史。v0.6.0 起，新账号不再导入 HAR/API 字段，也不提供自由 brand/model/UA 或未知设备恢复；固定使用 `sportrun device resolve --account <别名>` 的版本化有限目录与只读 `getHome` 验证，见 `docs/CLI.md`、`docs/USAGE.md` 和设备目录 `SOURCES.md`。

## 1. 执行结论

1. 当前代码的 getHome 请求字段、签名和 UA 构造与官方小程序一致；未发现当前请求/签名路径的客户端缺陷。
2. 000017 的语义由小程序客户端独立证据确认：它是服务端按账号拒绝“当前声明的设备不是该用户已绑定的手机设备”，不是通用签名/网络/登录错误。
3. 历史上唯一有记录的 000017，发生在本项目真实 config 的设备档案被网页测试改成 Redmi 22111317C 的窗口；改回 Xiaomi M2012K11AC 后 getHome 恢复 000000。该观察把 brand/model/UA 三者一起改变了，且没有保留原始 000017 响应，因此只能证明：设备声明与账号绑定不匹配会触发 000017，不能证明具体是 brand、model 还是 UA 字段，也不能证明该账号真实绑定的手机就是 Xiaomi。
4. 当前有效设备配置（2026-12-15 修订）是官方 HAR 的精确值：brand=`iPhone`、model=`iPhone Air<iPhone18,4>`、UA 为官方 Wi-Fi/4G 微信 UA；只读 getHome 返回 000000。历史 Xiaomi 精确值当前也返回 000000，Redmi 22111317C 仍返回 000017：该账号允许集合包含 Xiaomi 与 iPhone Air，不包含 Redmi。
5. 没有发现官方自助查看、注册、换绑或重置“常用设备”的 API 或小程序页面。可用的官方途径只有使用真实绑定手机，或通过人工客服/学校渠道处理；后者能力未被仓库证据确认。

## 2. 调用链

配置 → 账号 → 设备 → 请求 → 签名 → HTTP → 响应 → 错误处理：

- 配置加载：config.py 的 load_strict（example 默认 + 真实 config 覆盖）。
- 账号选择：runner.reload_config 读取 config openid/userid；canonical DB 仅用于按 openid 查可选账号级设备覆盖。
- 设备解析：device.py 的 resolve_profile（账号 extra.device 优先，否则全局 brand/model/ua），profile_issues 校验完整性/一致性。
- 请求构造：runner.get_home；等价 API 路径 api.SportRunAPI.invoke/get_home。
- 签名：getHome 的签名基串为 userid/openid/brand；model 在签名后追加；key=datakey。
- HTTP：POST /f/api/getHome，form-urlencoded，UA 来自同一设备快照。
- 解析/处理：post 保留业务 retcode；server_errors 将 000017 分类为 device_binding_rejected；run/morning/multi 等执行入口会中止、不重试、不改设备档案并记录 server_feedback；api smoke/repair 等诊断入口只报告，不写 feedback。

## 3. 证据表

| 假设 | 支持证据 | 反证/限制 | 置信度 |
|---|---|---|---|
| H1 配置/设备档案不一致 | 历史从 Redmi 改回 Xiaomi 后成功；HEAD 曾存在 runner 写死 Xiaomi、API 使用 config 的双源问题；当前工作树已统一。 | 历史改动同时改 brand/model/UA，无隔离实验；无法证明绑定值。 | 中高（历史近因） |
| H2 请求/签名缺陷 | 无。当前 getHome 字段/签名与官方客户端一致，离线重算签名通过。 | 无支持证据。 | 很低 |
| H3 服务端设备授权策略 | 客户端 000017 弹窗文案为“请使用已绑定的手机设备”；000016 是环境异常，两者分开。 | 具体比较字段/绑定建立/重置流程未知。 | 高（机制） |
| H4 登录/账号状态 | 当前身份与 canonical DB active 一致，getHome 000000。 | 无 000017 与身份同时异常的证据。 | 低 |
| H5 错误处理/工作流缺陷 | 历史上曾吞掉/泛化 000017；本次发现并修复了少量残留路径（见第 5 节）。 | 这些缺陷发生在服务端拒绝之后，不是 000017 的产生原因。 | 低（根因），中（诊断） |

## 4. API 能力结论

- 83 个注册接口中没有设备绑定/换绑/解绑/可信设备管理端点。
- 本次 getHome 样本和客户端代码中未发现返回账号绑定设备型号的字段；这不等于所有未来服务端版本都不会新增该字段。
- getRunLine 在 000012 残留跑步错误时可能返回该残留跑步记录的 brand/model；这是“上次未结束跑步的设备回显”，不等于账号绑定记录，且需要存在残留记录。
- 轨迹里的 deviceList 是校园打卡点设备，不是手机；runPunchCard 的 deviceId 也是打卡点设备。
- 小程序没有设备管理页面；000017 只弹“请使用已绑定的手机设备”提示。
- 官方可用的现实途径：用真实绑定手机打开 SportRun；或通过小程序“联系客服”/service@sportoa.com/学校体育管理方询问。仓库不能证明客服或学校能重置绑定。

## 5. 代码变更

本次调查未修改 getHome 签名或设备解析逻辑。针对调查发现的服务端拒绝后的处理残留，做了小的硬失败加固：

- runner：punch 重试返回 000017/000016/000009 时立即中止；清理残留跑步的 stopRun 若被设备拒绝则中止；跑后 getHome 若被设备拒绝则不标记本地完成；上传轨迹遇到硬拒绝不重试。
- morning：同类清理/punch 重试/跑后 getHome 硬拒绝处理；避免 watch 模式把 000017 当普通 transient 继续重试。
- api smoke：遇到 000017/000016/000009 停止后续只读探测。
- repair detect api：000017 时明确提示设备绑定，不再提示 creds/config。
- 新增 tests/test_device_runtime.py 中针对 getHome/getRunLine/startRun/stopRun/punch/cleanup/upload 的 000017 硬失败测试，以及 morning upload 硬/非硬失败、punch 拒绝后 stop 失败等回归测试；当前共 216 项测试。

这些改动只保证 000017 不会被误当成功/自动重试/自动改档案；它们不改变服务端设备授权结果。

## 6. 推荐解决路径

1. 在账号真实使用的手机上抓一次官方 SportRun 的 HAR（或读取 `wx.getSystemInfoSync()` 的 brand/model），直接取能返回 000000 的 `getHome` 三元组。iOS 的 model 是 `<营销名><<硬件标识>>`，例如 `iPhone Air<iPhone18,4>`，brand 是 `iPhone`；Android 直接使用接口返回值。当前 device.py 已支持 iOS 与 brand=Apple/iPhone，详见 `docs/HAR_2026-12-15_分析.md`。
2. 如果官方 App 在该手机上也报 000017，说明绑定关系需要服务端/人工处理；通过小程序联系客服、service@sportoa.com 或学校体育管理方询问换绑/重置流程。仓库没有证据表明存在自助接口。
3. 如果当前配置（Xiaomi/M2012K11AC）在官方手机端也失败，停止继续改 brand/model：这已经反驳“继续改本地设备值即可解决”的假设，应上报服务端绑定变化。
4. 如需继续技术定位，唯一安全且有价值的下一步是：在真实失败现场保留脱敏后的 HTTP 状态、retcode、retmsg、请求时间、当前有效 brand/model/UA（不记录 openid/userid/key），并确认失败发生在哪个账号/哪个设备档案。

## 7. 验证

- pytest -o addopts="" -q：216 passed，1 warning（anyio 弃用警告）。
- 每个 tests/test_*.py 独立进程运行：ISOLATION_OK。
- ruff check src tests：All checks passed。
- tools/check_version.py：0.6.0。
- tools/build_release.py：发布校验通过；产物 sportrun-win-x64-v0.6.0.zip SHA256 b3c4ff3e575844ac51cee5261d3021237d51c3182866c4a7a618a47088178bcb（报告不在发布包内，因此不会形成哈希循环）。
- 本次调查执行了一次只读 getHome（当前 Xiaomi 配置）：请求成功返回可解析 JSON，retcode=000000；API wrapper 未直接暴露 HTTP status。未 start/stop/上传，未新增/修改持久数据行。
- 未使用 startRun/stopRun/换绑接口进行探测；未进行设备型号组合暴力尝试。

## 8. 独立复审

Review Subagent 第一轮：PASS WITH NON-BLOCKING FINDINGS，无阻塞项。随后修复 M1（uploadFile 000017 被丢弃）、M2（morning punch 拒绝后 finally 重发 stopRun）和 N1（morning 把普通 upload 失败误分类为设备拒绝），并补充 morning upload、M2、startRun/stopRun 等回归测试。定向 re-check 最终结论：PASS，M1/M2/N1 均已解决，无阻塞 finding。全量 216 passed，ruff clean，28/28 测试文件独立进程通过，构建通过。最终产物 SHA256：b3c4ff3e575844ac51cee5261d3021237d51c3182866c4a7a618a47088178bcb。

## 9. 剩余不确定性

- 官方 HAR 已证明当前允许集合至少包含 `iPhone Air<iPhone18,4>` 与 `Xiaomi M2012K11AC`；集合的创建/扩容触发条件未知。
- 现有实验表明绑定判定以 model 精确匹配为核心，brand 非决定项；UA 是否参与尚未单独隔离。
- 是否存在服务端/学校侧自助换绑流程未知；仓库只证明没有客户端 API/UI。
- 当前 live getHome 成功，但用户若报告的是另一账号/另一配置/另一时间，需保留失败现场信息才能定位。
- 工作区存在一个任务开始前就有的未提交修改 data/api_spec_raw.json，其中包含真实 linekey/schoolkey；本次没有回退用户改动，也没有提交。若以后要提交/发布，必须先恢复 HEAD 或重新脱敏，这是一个 commit/release gate。

## 10. 2026-12-15 官方 HAR 修订摘要

- 官方客户端直接使用 `wx.getSystemInfoSync().brand/model`，没有二次格式化（app-service.js:6305/6338）。
- iPhone Air 实际值为：brand=`iPhone`、model=`iPhone Air<iPhone18,4>`、UA 为 `Mozilla/5.0 (iPhone; CPU iPhone OS 27_3 like Mac OS X) ... MicroMessenger/8.0.81(0x1800512c) NetType/4G ...`。
- 精确三元组 `getHome` 返回 000000；brand 换成 Apple 的同 model 也返回 000000。
- 旧 Xiaomi M2012K11AC 仍返回 000000；Redmi 22111317C 仍返回 000017，说明服务端允许集合是多设备集合。
- 服务端“常用设备”的创建/换绑没有客户端 API；HAR 开始时绑定已存在，无法从抓包确定创建时机。
- 通用办法：用官方手机/HAR 取精确 `(brand, model, UA)`；iOS 必须是 `营销名<硬件标识>`，不要用包装型号或只写营销名；按账号配置；官方 App 也 000017 时找客服/学校。

> 详细请求表、证据和通用方案见 `docs/HAR_2026-12-15_分析.md`。本报告未包含 openid、userid、签名 key、签名值、验证码或任何可复用凭据。
