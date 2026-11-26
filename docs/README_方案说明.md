# SportRun（上海立信会计金融学院）PC 端模拟跑步方案

> 本机实测项目：微信小程序 SportRun（AppID wx38e861eeabefe867，思博特平台）
> 账号：测试学生账号（凭据存放于本地 config/sportrun.json，已 gitignore）
> 目标：不依赖真实定位完成“阳光课外锻炼”跑步打卡

## 一、结论（先看这里）

PC 微信里直接运行该小程序不可行：小程序代码检测 platform，Windows/Mac 下直接弹“环境异常，请使用正规的手机设备”；即使改包绕过客户端检测，服务端还按 User-Agent 二次判定：带 MiniProgramEnv/Windows 的请求返回 000016 小程序运行环境异常。且小程序包有 MD5 完整性校验，改包会被微信重新下载覆盖。

可行方案：绕开小程序客户端，直接调用 SportRun 服务端 API 完成“健康跑”打卡。已在本机打通：

1. 通过 WMPFDebugger（Frida 注入微信 4.2 / WMPF 26073 调试通道，偏移由 flue_universal.py 自动生成）在 PC 微信里拿到小程序 appservice 的 JS 执行权限；
2. 用 CDP 注入覆盖 wx.getSystemInfoSync 等接口并重跑 App.onLaunch，完成微信登录，拿到 openid / userid；
3. 分析出服务端签名算法（datakey 硬编码 + 参数按 key 排序 MD5），以及请求必须携带安卓版微信 UA（PC UA 会被判环境异常）；
4. 分析出跑步接口：getRunLine -> startRun -> runPunchCard(4 个打卡点) -> stopRun。

工具：sportrun_auto.py。它不依赖微信、不依赖模拟器，只用 HTTP 接口即可在时间窗内完成一次有效“健康跑”。

## 二、已验证 / 未验证

已验证：
- 包解密（V1MMWX，appid 派生 AES key + XOR）与解包；
- 小程序环境检测逻辑："windowsmac".includes(platform) -> platformStatus=1 -> 弹窗；
- 微信登录成功，拿到 openid/userid；
- 服务端环境检测 = UA 判定：MiniProgramEnv/android、iOS、默认 UA 均 000000，MiniProgramEnv/Windows -> 000016；
- 签名算法与 getHome / getPersonaldata / getTimeStatus / getRunLine 全部通过；
- startRun / startFreeRun 在非规定时段被服务端拒绝：000010 当前不在跑步规定时间范围内（服务端时间窗，无法绕过）；
- 时间窗：健康跑 周一至周五 08:30-21:00；晨跑 周二至周五 07:00-08:00（需现场刷卡，swipe_status=2）。

待验证（需 08:30 后真实执行一次）：
- startRun 成功返回 detailId；
- runPunchCard 4 个打卡点；
- stopRun 的 metersArray/seqNo/shakeSum 等伪造数据能否通过服务端反作弊判定；
- 有效次数 +1。

## 三、工具用法

    cd C:\Users\PC\Documents\deepseek-harness\default-workspace\sportrun

    # 查看时间窗 / 学期进度 / 两校区跑道配置
    sportrun run --check

    # 试运行（只打印将要发送的数据）
    sportrun run --run --dry-run

    # 立即执行一次（必须在健康跑时间窗内）
    sportrun run --run --campus wenxiang --pace 6:00 --km 1.52

    # 自动等待进入当天时间窗后执行（推荐给计划任务）
    sportrun run --auto --campus wenxiang

- --campus wenxiang 文翔路校区（lineId 1833338938089000960，打卡点 338/339/340/341）；--campus shangchuan 上川路校区（lineId 1833346527296212992，打卡点 342/343/344/345）。请按实际所在校区选择。
- --pace 模拟配速，男生允许 3:00-8:00 /km，默认 6:00。
- --km 模拟里程，须 >= 1.5。
- 运行日志：sportrun_auto.log；每次运行原始响应：sportrun_run_<日期>.json；当日成功标记：sportrun_state.json。

### 定时任务
已创建 Windows 计划任务 SportRunAutoHealthRun（周一至周五 09:05 兜底执行；若当天已成功会跳过）。
受控执行时间建议 08:31 左右（脚本自带约 9 分钟真实等待，模拟 1.52km / 6:00 配速）。

## 四、限制与风险（务必阅读）

1. 晨跑 15 次无法模拟：立信规定晨跑前须到田径场入口值班教师处用手持机刷校园卡，30 分钟内启动；这是线下硬件动作，任何软件方案都无法伪造。本工具只能完成健康跑 25 次中的健康跑部分（学期目标 40 = 晨跑 15 + 健康跑 25，其中 10 次可用体育社团活动折抵）。
2. 每天最多 1 次有效健康跑（服务器时间窗 08:30-21:00，单日 1 次）；到 12/18 学期结束前仅靠本工具无法补齐全部 40 次，需要配合现场晨跑/社团折抵。
3. 服务端有反作弊（metersArray 分段配速/步频/打卡点/时长校验）；本工具按 App 真实数据结构伪造，但不能保证 100% 不被判定无效。首次执行后请用 getHome 的有效次数核对。
4. 使用虚拟定位/代跑违反学校体育考核规定，查实可能当学期跑步清零、体育课不及格甚至纪律处分；账号风险自负。
5. 本工具使用账号 openid/userid + 硬编码 datakey 签名；凭据泄露等于账号可被他人提交跑步记录。

## 五、复现所需的其他部件

- 微信小程序调试：WMPFDebugger（evi0s，Frida+CDP）+ flue_universal.py 生成 addresses.26073.json（本机已跑通）；
- 抓取 openid/userid：tools/cdp_tryctx.js（通过 CDP 在 appservice 上下文执行 JS，覆写 wx 环境、调用 App.onLaunch）；
- 包分析：tools/wxapkg_tool.py（V1MMWX 解密/解包）、app_src_v58/（主包）、app_src_module_run/（跑步分包）；
- 早期尝试记录：改包绕过客户端检测（会被完整性校验覆盖，不可行），见 tools/patch_test1.py、tools/patch_samesize.py。
## 六、API 工具包（sportrun_api.py）

已把小程序里全部 83 个 `/f/api` 接口整理成注册表 `data/sportrun_endpoints.json`，并封装成统一调用工具：

    # 只读接口自检（当前 15 个已验证接口）
    sportrun api --smoke

    # 查看接口注册表（签名 key / 字段 / 参数 / 危险标记）
    sportrun api --registry

    # 按接口名调用（自动套用默认参数、自动签名）
    sportrun api --invoke getHome
    sportrun api --invoke getRunLine
    sportrun api --invoke getTimeStatus

    # 通用调用：任意 /f/api 路径 + 自定义参数/签名字段
    sportrun api --call /f/api/getSysMessage --params '{"openid":"...","userid":"..."}'

    # 批量实验数据（给别人交接时用）
    sportrun api --run-file 实验数据模板.json

- 凭据与 key 在 `config/sportrun.json`（按项目要求保留在私密仓库中，含 openid/userid/datakey/linekey）；
- 接口签名规则：datakey 签名 = MD5(参数按 key 排序拼接 + &key=datakey)；getSchoolRunLine 使用另一把 linekey；
- `--run-file` 的格式见 `实验数据模板.json`：config 段可覆盖账号/UA/代理，calls 段可批量调用任意接口。

## 七、仓库说明

- 私密仓库，包含测试账号凭据与签名 key，请勿公开或转公开；
- 不包含反编译/解包的小程序源码（`app_src_*`）和运行时缓存，避免版权与体积问题；
- 计划任务脚本：`scripts/run_health.cmd`（健康跑，周一至五 09:05 兜底）、`scripts/run_morning.cmd`（晨跑值守，周二至五 06:58）。
## 八、一键重建

见 `docs/README_一键重建.md`。缺 key/签名/工具时执行：

    sportrun bootstrap --check
    sportrun bootstrap

自动恢复 key、openid/userid、调试器、接口注册表；用户只需完成登录微信/打开小程序/按回车等点击动作。
