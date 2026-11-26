#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SportRun API 工具包（安全测试用）
- 统一封装 83 个 /f/api 接口的调用方式（签名/无签名/查询字符串/文件上传）
- 支持外部测试数据文件：--config / --run-file
- 内置只读接口自检：--smoke
- 通用调用：--call PATH --params JSON --sign-fields a,b --sign-key KEY
"""
import argparse, hashlib, json, sys, time
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / 'sportrun_config.json'

DEFAULTS = {
    'api': 'https://go.sportoa.com',
    'datakey': 'f8c2a6e0d4b1f9c3a7e5d0b6f2a8c4e1',
    'linekey': '5d9b3f7a1c6e0d4b8f2a5c9e1d7b3f6a',
    'openid': '',
    'userid': '',
    'brand': 'Xiaomi',
    'model': 'M2012K11AC',
    'schoolId': '',
    'ua': ('Mozilla/5.0 (Linux; Android 13; M2012K11AC Build/TKQ1.220829.002; wv) '
           'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 '
           'Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 '
           'Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'),
    'proxies': None,
    'campus': {
        'wenxiang': {'areaNo': 'SH00100501', 'latitude': '31.048057', 'longitude': '121.196976'},
        'shangchuan': {'areaNo': 'SH00100502', 'latitude': '31.280848', 'longitude': '121.656922'},
    },
}

# 已确认签名规则的接口（其余接口用通用 raw 调用）
SPEC = {
    '/f/api/getHome':               {'sign': ['userid', 'openid', 'brand'], 'key': 'datakey', 'post_extra': {'model': 'model'}},
    '/f/api/getRunLine':            {'sign': None, 'note': '无签名，参数: openid,longitude,latitude,extendType,applyCount,areaNo,mileage,swipeStatus'},
    '/f/api/getSchoolRunLine':      {'sign': ['openid', 'longitude', 'latitude', 'areaNo'], 'key': 'linekey',
                                     'post_extra': {'extendType': '0', 'applyCount': '20', 'mileage': '0', 'swipeStatus': '0'}},
    '/f/api/startRun':              {'sign': ['openid', 'runType', 'longitude', 'latitude'], 'key': 'datakey'},
    '/f/api/startFreeRun':          {'sign': ['openid', 'longitude', 'latitude'], 'key': 'datakey', 'post_extra': {'runType': '2'}},
    '/f/api/startSchoolRun':        {'sign': ['openid', 'longitude', 'latitude'], 'key': 'datakey'},
    '/f/api/runPunchCard':          {'sign': ['openid', 'detailId', 'deviceId'], 'key': 'datakey'},
    '/f/api/getPunchCard':          {'sign': ['userid', 'detailId'], 'key': 'datakey'},
    '/f/api/suspendRun':            {'sign': ['openid', 'detailId', 'longitude', 'latitude', 'seqNo'], 'key': 'datakey'},
    '/f/api/recoveryRun':           {'sign': ['openid', 'detailId', 'longitude', 'latitude', 'seqNo'], 'key': 'datakey'},
    '/f/api/stopRun':               {'sign': ['openid', 'detailId', 'longitude', 'latitude', 'endTime', 'mileage', 'runType'], 'key': 'datakey'},
    '/f/api/stopFreeRun':           {'sign': ['openid', 'detailId', 'longitude', 'latitude', 'endTime', 'mileage', 'runType'], 'key': 'datakey'},
    '/f/api/stopSchoolRun':         {'sign': ['openid', 'detailId', 'longitude', 'latitude', 'endTime', 'mileage', 'runType'], 'key': 'datakey'},
    '/f/api/teacherStartRun':       {'sign': ['openid', 'runType', 'longitude', 'latitude'], 'key': 'datakey', 'danger': '教师端，需 userType=2'},
    '/f/api/teacherStopRun':        {'sign': ['openid', 'detailId', 'longitude', 'latitude', 'endTime', 'mileage', 'runType'], 'key': 'datakey', 'danger': '教师端'},
    '/f/api/compelStopRun':         {'sign': None, 'danger': '强制结束他人跑步，未验证'},
    '/f/api/getTimeStatus':         {'sign': None, 'query': ['mobileTime', 'userid', 'openid', 'schoolId', 'runType']},
    '/f/api/getTimeStatus2':        {'sign': None, 'body': {'mobileTime': 'now'}},
    '/f/api/getPersonaldata':       {'sign': None, 'query': ['openid', 'userid']},
    '/f/api/getRunsituation':       {'sign': None, 'query': ['userid', 'openid', 'dateDay']},
    '/f/api/getRunTime':            {'sign': None, 'body': {'openid': 'openid', 'detailId': 'detailId'}},
    '/f/api/queryDeviceMap':        {'sign': None},
    '/f/api/getHome':               {'sign': ['userid', 'openid', 'brand'], 'key': 'datakey'},
}


def md5(s):
    return hashlib.md5(s.encode('utf-8')).hexdigest()


def sort_key(d, key):
    items = []
    for k in sorted(d):
        v = d[k]
        if v is None or str(v) == '' or str(v) == '0':
            continue
        items.append('%s=%s' % (k, v))
    return '&'.join(items) + '&key=' + key


class SportRunAPI:
    def __init__(self, config=None, base_dir=None):
        self.base_dir = Path(base_dir) if base_dir else BASE_DIR
        self.cfg = dict(DEFAULTS)
        if CONFIG_PATH.exists():
            try:
                self.merge(json.loads(CONFIG_PATH.read_text(encoding='utf-8')))
            except Exception as e:
                print('[config] load error:', e)
        if config:
            self.merge(config)
        self.log = []

    def merge(self, data):
        for k, v in data.items():
            if k == 'campus' and isinstance(v, dict):
                self.cfg.setdefault('campus', {}).update(v)
            else:
                self.cfg[k] = v

    def val(self, name):
        """把字段名映射为配置值（用于测试数据文件里的占位符）。"""
        if name in self.cfg:
            return self.cfg[name]
        if name == 'now':
            return int(time.time())
        return ''

    def request(self, path, data=None, query=None, files=None, method='POST', raw_headers=None):
        url = self.cfg['api'] + path
        headers = {'User-Agent': self.cfg['ua']}
        if raw_headers:
            headers.update(raw_headers)
        kwargs = {'headers': headers, 'timeout': 30}
        if method.upper() == 'GET':
            kwargs['params'] = query or data or {}
        else:
            if query:
                kwargs['params'] = query
            if files:
                kwargs['files'] = files
                kwargs['data'] = data or {}
            else:
                headers['Content-Type'] = 'application/x-www-form-urlencoded'
                kwargs['data'] = data or {}
        last = None
        for proxies in ([self.cfg['proxies']] if self.cfg.get('proxies') else [None, {'http': 'http://127.0.0.1:7897', 'https': 'http://127.0.0.1:7897'}]):
            try:
                if proxies:
                    kwargs['proxies'] = proxies
                r = requests.request(method.upper(), url, **kwargs)
                try:
                    body = r.json()
                except Exception:
                    body = {'raw': r.text[:500]}
                item = {'path': path, 'http': r.status_code, 'request': data or query, 'response': body}
                self.log.append(item)
                return body
            except Exception as e:
                last = e
        return {'error': str(last)}

    # ---------- 通用签名调用 ----------
    def call(self, path, params=None, sign_fields=None, sign_key='datakey', method='POST',
             query=None, files=None, post_extra=None):
        data = dict(params or {})
        if sign_fields:
            base = {}
            for f in sign_fields:
                v = data.get(f)
                if v is None:
                    v = self.val(f)
                base[f] = v
            data['sign'] = md5(sort_key(base, self.cfg[sign_key]))
        if post_extra:
            for k, v in post_extra.items():
                data[k] = self.val(v) if isinstance(v, str) and v in DEFAULTS else v
        return self.request(path, data=data, query=query, files=files, method=method)

    # ---------- 常用封装 ----------
    def get_home(self):
        return self.call('/f/api/getHome', {'userid': self.cfg['userid'], 'openid': self.cfg['openid'],
                                            'brand': self.cfg['brand'], 'model': self.cfg['model']},
                         sign_fields=['userid', 'openid', 'brand'])

    def get_personal(self):
        return self.request('/f/api/getPersonaldata', query={'openid': self.cfg['openid'], 'userid': self.cfg['userid']},
                            method='POST')

    def get_time_status(self):
        return self.request('/f/api/getTimeStatus', query={
            'mobileTime': int(time.time()), 'userid': self.cfg['userid'],
            'openid': self.cfg['openid'], 'schoolId': self.cfg['schoolId'], 'runType': 1}, method='POST')

    def get_run_line(self, campus='shangchuan', apply_count=20):
        c = self.cfg['campus'][campus]
        return self.request('/f/api/getRunLine', data={
            'openid': self.cfg['openid'], 'longitude': c['longitude'], 'latitude': c['latitude'],
            'extendType': '0', 'applyCount': str(apply_count), 'areaNo': c['areaNo'],
            'mileage': '0', 'swipeStatus': '0'})

    def get_school_run_line(self, campus='shangchuan'):
        c = self.cfg['campus'][campus]
        return self.call('/f/api/getSchoolRunLine', {
            'openid': self.cfg['openid'], 'longitude': c['longitude'], 'latitude': c['latitude'],
            'areaNo': c['areaNo'], 'extendType': '0', 'applyCount': '20', 'mileage': '0', 'swipeStatus': '0'},
            sign_fields=['openid', 'longitude', 'latitude', 'areaNo'], sign_key='linekey')

    def start_run(self, campus='shangchuan', run_type=1, line=None):
        c = self.cfg['campus'][campus]
        line = line or self.get_run_line(campus)
        data = {'openid': self.cfg['openid'], 'runType': str(run_type),
                'longitude': line.get('longitude') or c['longitude'],
                'latitude': line.get('latitude') or c['latitude']}
        base = dict(data)
        data['sign'] = md5(sort_key(base, self.cfg['datakey']))
        data.update({'lineId': line.get('lineId', 0), 'userid': self.cfg['userid'], 'batchNo': '',
                     'areaNo': c['areaNo'], 'brand': self.cfg['brand'], 'model': self.cfg['model'],
                     'runEvidence': '', 'runSimilarity': ''})
        return self.request('/f/api/startRun', data=data)

    def punch_card(self, detail_id, device_id, latitude, longitude):
        base = {'openid': self.cfg['openid'], 'detailId': str(detail_id), 'deviceId': str(device_id)}
        data = dict(base)
        data['sign'] = md5(sort_key(base, self.cfg['datakey']))
        data['longitude'] = str(longitude)
        data['latitude'] = str(latitude)
        return self.request('/f/api/runPunchCard', data=data)

    def get_punch_card(self, detail_id):
        base = {'userid': self.cfg['userid'], 'detailId': str(detail_id)}
        data = dict(base)
        data['sign'] = md5(sort_key(base, self.cfg['datakey']))
        data['openid'] = self.cfg['openid']
        return self.request('/f/api/getPunchCard', data=data)

    def stop_run(self, detail_id, end_time, mileage, meters_array, seq_no=0, run_type=1, swipe_status=0,
                 brand=None, model=None):
        base = {'openid': self.cfg['openid'], 'detailId': str(detail_id), 'longitude': '', 'latitude': '',
                'endTime': str(end_time), 'mileage': str(mileage), 'runType': str(run_type)}
        data = dict(base)
        data['sign'] = md5(sort_key(base, self.cfg['datakey']))
        data.update({'brand': brand or self.cfg['brand'], 'model': model or self.cfg['model'],
                     'extentStatus': 1, 'checkType': 0, 'checkUpload': 2, 'continueCount': 0,
                     'positionCount': 0, 'seqNo': int(seq_no), 'fenceSum': 0, 'remarks': '999999',
                     'suspendTime': 0, 'suspendCount': 0, 'swipeStatus': int(swipe_status),
                     'metersArray': json.dumps(meters_array, ensure_ascii=False),
                     'shakeSum': 10})
        return self.request('/f/api/stopRun', data=data)


def smoke(api):
    """只读接口自检：全部不应产生记录/状态变更。"""
    checks = []
    def add(name, fn, expect='000000'):
        r = fn()
        ok = (isinstance(r, dict) and r.get('retcode') in (expect, '000009', '000005', '000010')) if expect else isinstance(r, dict)
        checks.append({'name': name, 'retcode': r.get('retcode') if isinstance(r, dict) else None,
                       'retmsg': r.get('retmsg') if isinstance(r, dict) else str(r), 'ok': bool(ok)})
    add('getHome', lambda: api.get_home())
    add('getPersonaldata', lambda: api.get_personal())
    add('getTimeStatus', lambda: api.get_time_status())
    add('getRunLine(shangchuan)', lambda: api.get_run_line('shangchuan'))
    add('getRunLine(wenxiang)', lambda: api.get_run_line('wenxiang'))
    add('getSchoolRunLine(shangchuan)', lambda: api.get_school_run_line('shangchuan'))
    add('getMessageList2', lambda: api.request('/f/api/getMessageList2', data={'openid': api.cfg['openid'], 'userid': api.cfg['userid']}))
    add('getRunsituation', lambda: api.request('/f/api/getRunsituation', query={'userid': api.cfg['userid'], 'openid': api.cfg['openid'], 'dateDay': ''}, method='POST'))
    ok = all(c['ok'] for c in checks)
    print(json.dumps({'config': {k: api.cfg.get(k) for k in ('api', 'openid', 'userid', 'schoolId')},
                      'all_ok': ok, 'checks': checks}, ensure_ascii=False, indent=1))
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', help='JSON 配置文件（覆盖默认凭据/UA/代理等）')
    ap.add_argument('--list', action='store_true', help='列出已收录接口')
    ap.add_argument('--smoke', action='store_true', help='只读接口自检')
    ap.add_argument('--call', help='通用调用接口路径，如 /f/api/getHome')
    ap.add_argument('--params', default='{}', help='JSON 参数')
    ap.add_argument('--sign-fields', default='', help='参与签名的字段，逗号分隔')
    ap.add_argument('--sign-key', default='datakey')
    ap.add_argument('--method', default='POST')
    ap.add_argument('--run-file', help='批量实验数据文件（JSON）')
    args = ap.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding='utf-8')) if args.config else None
    api = SportRunAPI(cfg)
    if args.list:
        print(json.dumps({'endpoints': json.loads((BASE_DIR / 'api_endpoints.json').read_text(encoding='utf-8'))},
                         ensure_ascii=False, indent=1)[:12000]); return
    if args.smoke:
        sys.exit(0 if smoke(api) else 1)
    if args.run_file:
        spec = json.loads(Path(args.run_file).read_text(encoding='utf-8'))
        if spec.get('config'):
            api.merge(spec['config'])
        results = []
        for call in spec.get('calls', []):
            params = {}
            for k, v in (call.get('params') or {}).items():
                params[k] = api.val(v) if isinstance(v, str) else v
            r = api.call(call['path'], params, sign_fields=call.get('sign_fields'),
                         sign_key=call.get('sign_key', 'datakey'), method=call.get('method', 'POST'),
                         query=call.get('query'), post_extra=call.get('post_extra'))
            results.append({'name': call.get('name', call['path']), 'response': r})
            print(json.dumps(results[-1], ensure_ascii=False)[:800])
        (BASE_DIR / 'api_run_result.json').write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding='utf-8')
        return
    if args.call:
        params = json.loads(args.params)
        fields = [x.strip() for x in args.sign_fields.split(',') if x.strip()] or None
        r = api.call(args.call, params, sign_fields=fields, sign_key=args.sign_key, method=args.method)
        print(json.dumps(r, ensure_ascii=False) if isinstance(r, dict) else r)
        return
    print('用法: --list | --smoke | --call PATH --params JSON [--sign-fields a,b] | --run-file data.json')


if __name__ == '__main__':
    main()