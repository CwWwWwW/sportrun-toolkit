# 服务端实际能看到什么（证据版）

> 本文只写**我们实际发送的字节**和**协议层必然可见**的内容；凡是需要服务端额外实现才能看到/推断的，单独标注“取决于服务端实现”。
> 数据来源：`tools/capture_outbound.py`、`tools/capture_tls.py` 对 `go.sportoa.com` 的真实请求复现（2026-11-27 03:50 左右）。

## 一、每个请求，服务端必然收到

### 1. 请求行（真实样例）

    POST /f/api/getTimeStatus?mobileTime=1795720000&userid=2025...&openid=ori0...&schoolId=SH001005&runType=1 HTTP/1.1

- 方法、完整路径、URL 查询串；openid/userid 在 URL 中明文出现。

### 2. 请求头（实测，按实际发送顺序）

    User-Agent: Mozilla/5.0 (Linux; Android 13; 22111317C ... MiniProgramEnv/android
    Accept-Encoding: gzip, deflate, br, zstd
    Accept: */*
    Connection: keep-alive
    Content-Length: 0        （URL 查询类请求；表单类为实际长度）
    Content-Type: application/x-www-form-urlencoded

**没有**发送：Cookie、Referer、Accept-Language、X-Requested-With、X-Token。
客户端每次请求都新建 TCP/TLS 连接（不复用会话），响应里的 Set-Cookie（网关 `tgw_l7_route`）不回传。

### 3. 连接层（服务端网关/CDN/网络设备可记录）

- 源出口 IP、源端口、目标 IP/端口；
- TLS SNI = go.sportoa.com；TLS 客户端指纹（JA3/JA4，若采集）；
- HTTP 版本：实测响应 `raw_version=11`，即 **HTTP/1.1**；
- 请求时间、字节数、连接频率、重试节奏、返回码。

## 二、由请求内容必然可关联的信息（服务端自有数据内）

- **身份**：openid、userid 几乎每个请求都明文携带，且**没有 token**；服务端据此直接关联账号、学号、姓名、学校（其数据库）。
- **行为序列**：调用了哪些接口、先后顺序、时间、参数、失败码（含窗口外失败的 start 请求）。
- **跑步业务数据**：startRun 的坐标/lineId/areaNo；每次 runPunchCard 的 detailId/deviceId/坐标；stopRun 的 endTime/mileage/runType/swipeStatus/metersArray。
- **客户端声明**：UA 里的微信版本、机型字符串；brand/model 参数。
- **网络位置**：出口 IP 归属地/运营商/是否校园网（若接 IP 库）。
- **跨系统关联**：若与学校系统/刷卡数据打通，可关联校园卡刷卡时间、体育成绩系统。

## 三、我们实际发送的业务字段（按接口）

| 接口 | 传输 | 服务端看到的参数 |
|---|---|---|
| getHome | 表单 | userid, openid, brand, model, sign |
| getPersonaldata | URL 查询 | openid, userid |
| getTimeStatus | URL 查询 | mobileTime, userid, openid, schoolId, runType |
| getRunLine | 表单 | openid, longitude, latitude, extendType, applyCount, areaNo, mileage, swipeStatus |
| startRun | 表单 | 签名(openid,runType,longitude,latitude)+sign，另加 lineId,userid,batchNo=空,areaNo,brand,model,runEvidence=空,runSimilarity=空 |
| runPunchCard ×N | 表单 | 签名(openid,detailId,deviceId)+sign，另加 longitude,latitude（=打卡点精确坐标） |
| stopRun | 表单 | 签名(openid,detailId,longitude=空,latitude=空,endTime,mileage,runType)+sign，另加 brand,model,extentStatus=1,checkType=0,checkUpload=2,continueCount=0,positionCount=0,seqNo,fenceSum=0,remarks=999999,suspendTime=0,suspendCount=0,swipeStatus,metersArray,shakeSum=10 |
| authLogin?code= | URL 查询 | code(一次性登录码)、IP、UA（仅重建凭据/调试时调用） |

## 四、metersArray：服务端能看到的“运动轨迹”字段（实测样例）

    {"meters": 85.34, "seqNo": 29, "fencenum": 0, "times": 29.41,
     "shakeCount": 9, "swingStrongCount": 4, "speed": 2.9,
     "dateTime": "2026/11/27 03:49:46"}

- 每约 30 秒一条，条数 = 跑步时长/30 取整；
- 典型特征：间隔固定 29.41s、每段 meters 85–87（约 2.9 m/s）、fencenum 恒 0、shakeCount 9–16 随机、swingStrongCount 1–4、速度线性；
- 总里程与时长由客户端决定后提交。

## 五、已验证服务端确实执行的校验（来自真实返回码）

| 校验 | 证据 |
|---|---|
| 跑步时间窗 | 03:35 实测 startRun / startFreeRun 均返回 `000010 当前不在跑步规定时间范围内！` |
| UA 环境检测 | PC UA 返回 `000016 小程序运行环境异常！`（早期实测） |
| 签名校验 | 错误 sign 被拒绝（早期接口探测） |
| 校园跑配置 | getSchoolRunLine 返回 `999999 学校未设置设备` |
| 起跑接口类型 | 三类 start 接口（健康跑/自由跑/校园跑）都被窗口/配置约束 |

## 六、明确未知（不做断言，需服务端才能确认）

- 是否记录或校验 Referer、Cookie、Accept-Encoding 差异；
- 是否做 TLS/JA3/HTTP2 指纹检测（客户端无法观测服务端内部）；
- 是否校验 runEvidence/runSimilarity 为空、positionCount/continueCount/fenceSum=0；
- 是否用 AI 相似度模型（配置里有 getRunAiRule/getRunAidata，规则未实测）；
- 是否随机抽查人脸/自拍/蓝牙/现场（账号 checkType=0、checkUpload=2，未触发过）；
- 晨跑未刷卡时 startRun 的确切错误码（需 07:00 窗口实测）；
- 每日有效次数上限与重复提交策略（未实测）。

## 七、服务端看不到的（客户端侧）

- 本机文件、日志、配置、浏览器、未使用的其他账号、生成请求的工具；
- （除非做传输层指纹）无法从 HTTP 内容区分请求由 Python 还是微信客户端发出；
- 无法看到本机的定位/GPS 原始数据（因为根本没有真实定位，只有我们提交的坐标）。

## 八、与真实微信小程序的已知差异（我们这边的事实；服务端是否利用=未知）

- 无 Referer（真实小程序 wx.request 通常带 servicewechat.com 的 Referer）；
- Accept-Encoding 含 br/zstd；无 Cookie 回传；每次新建连接、无连接复用；HTTP/1.1；
- 所有 runEvidence/runSimilarity 为空，不调用 uploadRunEvidence/uploadFile/uploadImg；
- positionCount=0、continueCount=0、fenceSum=0、suspendTime=0、suspendCount=0、shakeSum=10 固定；
- metersArray 规律性强（固定间隔、线性速度）；
- 起跑坐标=跑道起点，打卡坐标=打卡点坐标，stop 坐标为字段空串；
- 非窗口时段存在 startRun/startFreeRun 探测请求（03:35 真实发起过 3 次不同 start 接口）。

## 九、对应服务端检测建议（可选）

1. 传输层：JA3/JA4、HTTP 版本/ALPN、Referer/Cookie 与真实微信客户端一致性；
2. 证据层：runEvidence/runSimilarity 非空校验、上传文件完整性、checkType/checkUpload 与历史一致；
3. 运动学：positionCount/continueCount/fenceSum 与 metersArray 一致、shakeCount/swingStrongCount 分布、配速与打卡间隔；
4. 行为：窗口外 start 探测告警、同 IP 多账号、每日次数与时间分布异常；
5. 身份：写接口绑定一次性 token/设备证明，避免 openid 明文直用。
