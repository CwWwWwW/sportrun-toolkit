#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SportRun API 工具包（安全测试用）
- 封装 SportRun 小程序全部 83 个 /f/api 接口的调用方式（签名/无签名/查询/上传）
- 注册表运动：sportrun_endpoints.json（路径、参数、签名 key、字段、验证状态、危险标记）
- 支持外部实验数据：--config / --run-file
- 只读自检：--smoke
"""
import argparse, copy, hashlib, json, sys, time
from pathlib import Path

import requests

from . import privacy
from . import config as config_mod
from . import device as device_mod
from . import server_errors

from .paths import ROOT as BASE_DIR
CONFIG_PATH = BASE_DIR / 'config/sportrun.json'
REGISTRY_PATH = BASE_DIR / 'data/sportrun_endpoints.json'

DEFAULTS = {
    'api': 'https://go.sportoa.com',
    'datakey': '',
    'linekey': '',
    'openid': '',
    'userid': '',
    'schoolId': 'SH001005',
    'proxies': None,
    'campus': {
        'wenxiang': {'areaNo': 'SH00100501', 'latitude': '31.048057', 'longitude': '121.196976'},
        'shangchuan': {'areaNo': 'SH00100502', 'latitude': '31.280848', 'longitude': '121.656922'},
    },
}
LOCAL_PROXY = {'http': 'http://127.0.0.1:7897', 'https': 'http://127.0.0.1:7897'}

try:
    REGISTRY = {e['path']: e for e in json.loads(REGISTRY_PATH.read_text(encoding='utf-8'))}
except Exception:
    REGISTRY = {}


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
    def __init__(self, config=None):
        self.cfg = copy.deepcopy(DEFAULTS)
        self.log = []
        self.device_profile = None
        try:
            self.merge(config_mod.load_strict(CONFIG_PATH))
        except Exception as e:
            raise ValueError('配置加载失败（不会静默使用默认设备）: %s' % e)
        if config:
            self.merge(config)
        self.refresh_device()

    def refresh_device(self):
        openid = str(self.cfg.get('openid') or '')
        account = None
        if openid:
            try:
                from . import db
                if db.MASTER_PATH.exists():
                    account = db.get_account(openid)
            except Exception:
                account = None
        profile = device_mod.resolve_profile(self.cfg, account)
        self.device_profile = profile
        self.cfg['brand'] = profile.brand
        self.cfg['model'] = profile.model
        self.cfg['ua'] = profile.user_agent
        return profile

    def merge(self, data):
        for k, v in data.items():
            if k == 'campus' and isinstance(v, dict):
                self.cfg.setdefault('campus', {}).update(v)
            else:
                self.cfg[k] = v

    def val(self, name):
        if name in self.cfg:
            return self.cfg[name]
        if name == 'now':
            return int(time.time())
        return ''

    def request(self, path, data=None, query=None, files=None, method='POST', extra_headers=None):
        url = self.cfg['api'] + path
        headers = {'User-Agent': self.device_profile.user_agent}
        if not files:
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        if extra_headers:
            headers.update(extra_headers)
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
                kwargs['data'] = data or {}
        cfg_proxies = self.cfg.get('proxies')
        if isinstance(cfg_proxies, str) and cfg_proxies.strip():
            try:
                cfg_proxies = json.loads(cfg_proxies)
            except Exception:
                cfg_proxies = None
        proxies_list = [cfg_proxies] if cfg_proxies else [None, LOCAL_PROXY]
        last = None
        for proxies in proxies_list:
            try:
                pk = dict(kwargs)
                if proxies:
                    pk['proxies'] = proxies
                r = requests.request(method.upper(), url, **pk)
                try:
                    body = r.json()
                except Exception:
                    body = {'raw': r.text[:500], 'http': r.status_code}
                self.log.append({'path': path, 'http': r.status_code, 'request': data or query, 'response': body})
                return body
            except Exception as e:
                last = e
        return {'error': str(last)}

    # ---------------- 注册表驱动 ----------------
    def find(self, name):
        if name in REGISTRY:
            return REGISTRY[name]
        hits = [e for p, e in REGISTRY.items() if p.endswith('/' + name) or p.split('/')[-1] == name]
        return hits[0] if hits else None

    def resolve(self, v):
        if not isinstance(v, str) or not v.startswith('$'):
            return v
        expr = v[1:]
        if expr == 'now':
            return int(time.time())
        cur = self.cfg
        for part in expr.split('.'):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return ''
        return cur

    def invoke(self, name, params=None, sign_key_override=None, sign_fields_override=None):
        e = self.find(name)
        if not e:
            return {'error': 'unknown endpoint: %s' % name}
        merged = {}
        for k, v in (e.get('defaults') or {}).items():
            merged[k] = self.resolve(v)
        merged.update(params or {})
        for k in ('openid', 'userid', 'brand', 'model'):
            if k in (e.get('params') or []) and not merged.get(k) and self.cfg.get(k):
                merged[k] = self.cfg[k]
        sign_fields = sign_fields_override or e.get('sign_fields')
        sign_key = sign_key_override or e.get('sign_key')
        if sign_fields and not sign_key:
            print('[sign] 接口 %s 注册表缺少 sign_key，跳过签名（历史注册表数据问题）' % name)
        elif sign_fields and sign_key:
            key = self.cfg.get(sign_key)
            if not key:
                return {'retcode': 'NO_KEY', 'retmsg': '缺少签名密钥 %s（请先运行 sportrun keys）' % sign_key}
            base = {}
            for fld in sign_fields:
                v = merged.get(fld)
                if v is None:
                    v = self.val(fld)
                    if v != '' and v is not None:
                        merged[fld] = v
                base[fld] = v
            merged['sign'] = md5(sort_key(base, key))
        if e.get('transport') == 'query':
            return self.request(e['path'], query=merged, method=e.get('method', 'POST'))
        return self.request(e['path'], data=merged, method=e.get('method', 'POST'))

    # ---------------- 常用封装 ----------------
    def get_home(self):
        return self.invoke('getHome')

    def get_personal(self):
        return self.invoke('getPersonaldata')

    def get_time_status(self):
        return self.invoke('getTimeStatus')

    def get_run_line(self, campus='shangchuan', apply_count=20):
        c = self.cfg['campus'][campus]
        return self.request('/f/api/getRunLine', data={
            'openid': self.cfg['openid'], 'longitude': c['longitude'], 'latitude': c['latitude'],
            'extendType': '0', 'applyCount': str(apply_count), 'areaNo': c['areaNo'],
            'mileage': '0', 'swipeStatus': '0'})

    def get_school_run_line(self, campus='shangchuan'):
        c = self.cfg['campus'][campus]
        return self.invoke('getSchoolRunLine', {
            'openid': self.cfg['openid'], 'longitude': c['longitude'], 'latitude': c['latitude'],
            'areaNo': c['areaNo'], 'extendType': '0', 'applyCount': '20', 'mileage': '0', 'swipeStatus': '0'})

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
                     'runEvidence': '', 'runSimilarity': 0})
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

    def stop_run(self, detail_id, end_time, mileage, meters_array, seq_no=0, run_type=1,
                 swipe_status=0, brand=None, model=None):
        base = {'openid': self.cfg['openid'], 'detailId': str(detail_id), 'longitude': '', 'latitude': '',
                'endTime': str(end_time), 'mileage': str(mileage), 'runType': str(run_type)}
        data = dict(base)
        data['sign'] = md5(sort_key(base, self.cfg['datakey']))
        data.update({'brand': brand or self.cfg['brand'], 'model': model or self.cfg['model'],
                     'extentStatus': 1, 'checkType': 0, 'checkUpload': 2, 'continueCount': 0,
                     'positionCount': 0, 'seqNo': int(seq_no), 'fenceSum': 0, 'remarks': '999999',
                     'suspendTime': 0, 'suspendCount': 0, 'swipeStatus': int(swipe_status),
                     'metersArray': json.dumps(meters_array, ensure_ascii=False), 'shakeSum': 10})
        return self.request('/f/api/stopRun', data=data)


READONLY_VERIFIED = [
    'getHome', 'getPersonaldata', 'getTimeStatus', 'getRunLine', 'getMessageList2', 'getSysMessage',
    'getPersonalVenuedata', 'runSet', 'termExerciseRule', 'problemList', 'getAudioModifiedList',
    'getUpdateUserWeChat', 'queryStudentInfo', 'getOtherUrl', 'getupdateEvidence', 'getRunCheckList',
    'getRunAiRule', 'getRunAidata', 'runRank', 'queryHealth', 'runScore', 'findSchool', 'getExerciseStatus',
    'getImageList', 'getMessageDetail', 'getMessageList', 'getHisAllTrajectory', 'getExerciseDetail',
    'getTimeStatus2', 'queryPrescription', 'getVoiceprintNumber', 'hisRuntermRecord', 'runtermRecord',
    'getAllTrajectory']


def smoke(api):
    checks = []
    deadline = time.time() + 120
    for name in READONLY_VERIFIED:
        if time.time() >= deadline:
            checks.append({'name': name, 'retcode': 'SKIPPED', 'retmsg': '冒烟总时长超过 120 秒，跳过剩余接口'})
            continue
        r = api.invoke(name)
        err = server_errors.classify_server_error(r) if isinstance(r, dict) else None
        checks.append({'name': name, 'retcode': r.get('retcode') if isinstance(r, dict) else None,
                       'retmsg': r.get('retmsg') if isinstance(r, dict) else str(r)[:100],
                       'category': err.category if err else 'ok'})
        if err and err.code in ('000017', '000016', '000009'):
            checks.append({'name': 'aborted', 'retcode': err.code,
                           'retmsg': '遇到设备/环境/身份拒绝，停止后续只读探测',
                           'category': err.category})
            break
    ok_codes = ('000000', '000010', '000005', '000012', '000013', '000015', '999999', 'SKIPPED')
    cred_bad = any(c['retcode'] == '999999' and c['name'] in ('getHome', 'getPersonaldata', 'getTimeStatus')
                   for c in checks)
    ok = (not cred_bad) and all(c['retcode'] in ok_codes for c in checks)
    print(json.dumps({'all_ok': ok, 'checks': checks}, ensure_ascii=False, indent=1))
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sportrun api')
    ap.add_argument('--config')
    ap.add_argument('--smoke', action='store_true')
    ap.add_argument('--registry', action='store_true')
    ap.add_argument('--invoke', help='按注册表调用接口，如 getHome / /f/api/getSysMessage')
    ap.add_argument('--params', default='{}')
    ap.add_argument('--sign-fields', default='')
    ap.add_argument('--sign-key', default='')
    ap.add_argument('--call', help='直接调用 /f/api/... 路径')
    ap.add_argument('--method', default='POST')
    ap.add_argument('--run-file', help='批量实验数据 JSON')
    ap.add_argument('--no-redact', action='store_true', help='输出不脱敏（默认对 openid/userid/sign 等脱敏）')
    args = ap.parse_args(argv)
    cfg = json.loads(Path(args.config).read_text(encoding='utf-8')) if args.config else None
    try:
        api = SportRunAPI(cfg)
    except Exception as e:
        print('[api] 配置/设备校验失败: %s' % e, file=sys.stderr)
        return 2
    if args.registry:
        items = [{'path': e['path'], 'sign_key': e.get('sign_key'), 'sign_fields': e.get('sign_fields'),
                  'transport': e.get('transport'), 'verified': e.get('verified'),
                  'danger': e.get('danger'), 'note': e.get('note')} for e in REGISTRY.values()]
        print(json.dumps({'total': len(items), 'items': items}, ensure_ascii=False, indent=1)[:20000])
        return
    if args.smoke:
        sys.exit(0 if smoke(api) else 1)
    if args.invoke:
        params = json.loads(args.params)
        fields = [x.strip() for x in args.sign_fields.split(',') if x.strip()] or None
        r = api.invoke(args.invoke, params, sign_fields_override=fields,
                       sign_key_override=args.sign_key or None)
        print(json.dumps(r, ensure_ascii=False) if args.no_redact else privacy.redact_json(r))
        return
    if args.call:
        params = json.loads(args.params)
        fields = [x.strip() for x in args.sign_fields.split(',') if x.strip()] or None
        if fields:
            base = {k: params.get(k) for k in fields}
            params['sign'] = md5(sort_key(base, api.cfg['datakey']))
        r = api.request(args.call, data=params, method=args.method)
        print(json.dumps(r, ensure_ascii=False) if args.no_redact else privacy.redact_json(r))
        return
    if args.run_file:
        spec = json.loads(Path(args.run_file).read_text(encoding='utf-8'))
        if spec.get('config'):
            api.merge(spec['config'])
            try:
                api.refresh_device()
            except Exception as e:
                print('[config] 设备配置无效: %s' % e, file=sys.stderr)
                return 2
        results = []
        for c in spec.get('calls', []):
            params = {}
            for k, v in (c.get('params') or {}).items():
                params[k] = api.resolve(v) if isinstance(v, str) else v
            r = api.invoke(c.get('invoke') or c.get('path'), params,
                           sign_key_override=c.get('sign_key'),
                           sign_fields_override=c.get('sign_fields'))
            results.append({'name': c.get('name', c.get('invoke') or c.get('path')), 'response': r})
            print(json.dumps(results[-1], ensure_ascii=False)[:600] if args.no_redact else privacy.redact_json(results[-1])[:600])
        out = results if args.no_redact else privacy.redact_obj(results)
        (BASE_DIR / 'work').mkdir(parents=True, exist_ok=True)
        (BASE_DIR / 'work' / 'api_run_result.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
        return
    print('用法: --smoke | --registry | --invoke NAME [--params JSON] | --call PATH | --run-file data.json')


if __name__ == '__main__':
    main()