#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""网页「服务端能看到什么」区块：真实出站请求复现 + 本次跑步发送字段（不发网络请求）。"""
import html, json, math
from datetime import datetime


def _esc(v):
    return html.escape(str(v))


def _table(headers, rows):
    out = ['<table><tr>' + ''.join('<th>%s</th>' % _esc(h) for h in headers) + '</tr>']
    for row in rows:
        out.append('<tr>' + ''.join('<td>%s</td>' % _esc(c) for c in row) + '</tr>')
    out.append('</table>')
    return ''.join(out)


def _pre(text):
    return '<pre class="code">%s</pre>' % html.escape(text)


def _request_line(cfg):
    api = str(cfg.get('api') or 'https://go.sportoa.com')
    params = [
        ('mobileTime', str(int(datetime.now().timestamp()))),
        ('userid', str(cfg.get('userid', ''))),
        ('openid', str(cfg.get('openid', ''))),
        ('schoolId', str(cfg.get('schoolId', ''))),
        ('runType', '1'),
    ]
    qs = '&'.join('%s=%s' % (k, v) for k, v in params)
    return 'POST ' + api.replace('https://', '') + '/f/api/getTimeStatus?' + qs + ' HTTP/1.1'


def _headers(cfg):
    try:
        import requests
        api = str(cfg.get('api') or 'https://go.sportoa.com')
        url = api.rstrip('/') + '/f/api/getTimeStatus'
        params = {'mobileTime': int(datetime.now().timestamp()), 'userid': cfg.get('userid', ''),
                  'openid': cfg.get('openid', ''), 'schoolId': cfg.get('schoolId', ''), 'runType': '1'}
        prep = requests.Session().prepare_request(requests.Request(
            'POST', url, headers={'User-Agent': str(cfg.get('ua', ''))}, params=params))
        return list(prep.headers.items())
    except Exception as e:
        return [('error', str(e))]


def _pace_seconds(cfg):
    try:
        mm, ss = str(cfg.get('pace') or '6:00').split(':')
        return int(mm) * 60 + int(ss)
    except Exception:
        return 360


def _meters_sample(cfg):
    pace = _pace_seconds(cfg)
    try:
        km = float(cfg.get('km') or 1.52)
    except Exception:
        km = 1.52
    duration = max(60.0, pace * km)
    total_m = km * 1000.0
    count = max(1, int(math.ceil(duration / 30.0)))
    per = round(total_m / count, 2)
    times = round(duration / count, 2)
    first = {'meters': per, 'seqNo': count - 1, 'fencenum': 0, 'times': times,
             'shakeCount': 9, 'swingStrongCount': 4,
             'speed': round(per / times, 2) if times else 0,
             'dateTime': datetime.now().strftime('%Y/%m/%d %H:%M:%S')}
    return count, round(total_m / 1000.0, 2), first


def render_server_view(cfg):
    campus = str(cfg.get('campus_default') or 'shangchuan')
    area = ((cfg.get('campus') or {}).get(campus) or {}).get('areaNo', '')
    lat = ((cfg.get('campus') or {}).get(campus) or {}).get('latitude', '')
    lng = ((cfg.get('campus') or {}).get(campus) or {}).get('longitude', '')
    count, km, sample = _meters_sample(cfg)
    parts = []
    parts.append('<p class="muted">以下内容由<b>真实 PreparedRequest 复现</b>与 docs/SERVER_VISIBLE.md 生成；页面加载<b>不会</b>向服务端发请求。</p>')
    parts.append('<h3>1) 每个请求服务端必然收到</h3>')
    parts.append(_pre(_request_line(cfg)))
    parts.append('<p class="muted">请求头（实际发送顺序，完整值）：</p>')
    parts.append(_table(['Header', '实际发送值'], _headers(cfg)))
    parts.append('<p class="muted">未发送：Cookie、Referer、Accept-Language、X-Requested-With；客户端每次新建 TCP/TLS 连接；HTTP/1.1 已实测（服务端响应 raw_version=11）。连接层服务端/网关还能看到：出口 IP、端口、TLS SNI、时间、频率、字节数。</p>')
    parts.append('<h3>2) 服务端可直接关联的身份与数据</h3>')
    parts.append(_table(['项目', '当前值/说明'], [
        ('openid', str(cfg.get('openid', ''))),
        ('userid', str(cfg.get('userid', ''))),
        ('schoolId', str(cfg.get('schoolId', ''))),
        ('brand / model', '%s / %s' % (cfg.get('brand', ''), cfg.get('model', ''))),
        ('默认校区 / areaNo', '%s / %s' % (campus, area)),
        ('服务端还能关联', '账号档案（学号/姓名/学校）、历史跑步记录、出口 IP 归属地/运营商、与学校刷卡/体测系统的匹配数据（若打通）'),
    ]))
    parts.append('<h3>3) 本次跑步将发送的业务字段（服务端可见）</h3>')
    parts.append(_table(['接口', '传输', '字段与当前值'], [
        ('getHome', '表单', 'userid=%s, openid=%s, brand=%s, model=%s, sign=md5(...)' % (
            cfg.get('userid', ''), cfg.get('openid', ''), cfg.get('brand', ''), cfg.get('model', ''))),
        ('getTimeStatus', 'URL 查询', 'mobileTime=当前时间戳, userid=%s, openid=%s, schoolId=%s, runType=1' % (
            cfg.get('userid', ''), cfg.get('openid', ''), cfg.get('schoolId', ''))),
        ('getRunLine', '表单', 'openid, longitude=%s, latitude=%s, extendType=0, applyCount=20, areaNo=%s, mileage=0, swipeStatus=0' % (
            lng, lat, area)),
        ('startRun', '表单', '签名(openid,runType=1,longitude,latitude)+sign，另加 lineId=服务端返回, userid=%s, batchNo=空, areaNo=%s, brand, model, runEvidence=空, runSimilarity=空' % (
            cfg.get('userid', ''), area)),
        ('runPunchCard x4', '表单', '签名(openid,detailId,deviceId)+sign，另加 longitude/latitude=打卡点精确坐标（服务端返回的四个点）'),
        ('stopRun', '表单', '签名(openid,detailId,longitude=空,latitude=空,endTime,mileage,runType=1)+sign，另加 brand, model, extentStatus=1, checkType=0, checkUpload=2, continueCount=0, positionCount=0, seqNo=%d, fenceSum=0, remarks=999999, suspendTime=0, suspendCount=0, swipeStatus, metersArray, shakeSum=10' % count),
    ]))
    parts.append('<h3>4) metersArray 样例（服务端会收到的轨迹）</h3>')
    parts.append(_pre('条数: %d 条（约每 30 秒一条）\n总里程: %.2f km\n第一条: %s' % (
        count, km, json.dumps(sample, ensure_ascii=False))))
    parts.append('<p class="muted">特征：间隔固定、速度线性、fencenum=0；服务端可据此做运动学异常检测（是否检测=未知）。</p>')
    parts.append('<h3>5) 已验证服务端确实执行的校验</h3>')
    parts.append(_table(['校验', '真实证据'], [
        ('跑步时间窗', 'startRun / startFreeRun 返回 000010 当前不在跑步规定时间范围内'),
        ('UA 环境检测', 'PC UA 返回 000016 小程序运行环境异常'),
        ('签名校验', '错误 sign 被拒绝'),
        ('校园跑配置', 'getSchoolRunLine 返回 999999 学校未设置设备'),
    ]))
    parts.append('<h3>6) 明确未知（页面不瞎写，需服务端确认）</h3>')
    parts.append('<ul class="muted"><li>是否记录/校验 Referer、Cookie、Accept-Encoding 差异；</li>'
                 '<li>是否做 TLS/JA3/HTTP2 指纹检测；</li>'
                 '<li>是否校验 runEvidence/runSimilarity 为空、positionCount/continueCount/fenceSum=0；</li>'
                 '<li>是否使用 AI 相似度模型、随机抽查人脸/蓝牙/现场；</li>'
                 '<li>晨跑未刷卡时 startRun 的真实错误码、每日有效次数上限（均未实测）。</li></ul>')
    parts.append('<h3>7) 与真实微信小程序的已知差异（服务端是否利用=未知）</h3>')
    parts.append('<ul class="muted"><li>无 Referer；Accept-Encoding 含 br/zstd；无 Cookie 回传；每次新建连接；HTTP/1.1；</li>'
                 '<li>runEvidence/runSimilarity 为空，不调用 uploadRunEvidence/uploadFile/uploadImg；</li>'
                 '<li>positionCount=0、continueCount=0、fenceSum=0、suspendTime=0、suspendCount=0、shakeSum=10；</li>'
                 '<li>metersArray 规律性强；起跑/打卡坐标固定；stop 坐标为字段空串。</li></ul>')
    parts.append('<p class="muted">完整证据（含原始 header、字段表、未知项）见仓库 docs/SERVER_VISIBLE.md。</p>')
    return '\n'.join(parts)
