#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""凭据检测/同步：读取当前已登录微信的 openid/userid，并自动切换+录入账号。

用法:
  sportrun creds                 检测当前微信凭据；与配置不一致就切换并录入 accounts.json
  sportrun creds --detect        只检测并打印（不写配置/账号）
  sportrun creds --sync          同默认行为（显式指定）
  sportrun creds --name 别名      同步时新账号使用的别名
  sportrun creds --no-record     只更新 config，不写入 accounts.json

前置条件：WMPFDebugger 已启动、PC 微信已登录、SportRun 小程序已打开。
"""
import argparse
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from .paths import ROOT
from . import runner as A
from . import privacy

CFG_PATH = ROOT / 'config/sportrun.json'
ACCOUNTS_PATH = ROOT / 'config/accounts.json'

USAGE = '''凭据检测/同步用法:
  sportrun creds                 检测当前微信凭据，变化时自动切换并录入账号
  sportrun creds --detect        只检测并打印（不写任何文件）
  sportrun creds --sync          显式同步（默认行为）
  sportrun creds --name 别名      指定新账号别名
  sportrun creds --no-record     只更新 config，不写 accounts.json
前置：WMPFDebugger 已启动 + 微信已登录 + SportRun 小程序已打开。'''


def _atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix='.tmp-', suffix='.json')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except Exception:
            pass


def _load_json(path, default):
    try:
        from .config import read_json_file
        return read_json_file(Path(path))
    except FileNotFoundError:
        return default
    except Exception as e:
        print('读取失败 %s: %s' % (path, e))
        return default


def _save_json(path, data):
    _atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2))


def _mask(v):
    return privacy.mask_text(str(v or ''))


def detect_current_credential(timeout=60):
    """读取当前登录微信的 openid/userid（不写文件）。"""
    code = A.get_wxlogin_code(timeout=timeout)
    if not code:
        return {'ok': False, 'retmsg': '无法获取 wx.login code：请确认微信已登录、SportRun 已打开、WMPFDebugger 在线'}
    import urllib.parse
    try:
        r = A._request('GET', A.API + '/f/wx/authLogin?code=' + urllib.parse.quote(code),
                       headers={'User-Agent': A.UA}, timeout=30)
    except Exception as e:
        return {'ok': False, 'retmsg': 'authLogin 请求失败: %s' % e}
    try:
        data = r.json()
    except Exception:
        return {'ok': False, 'retmsg': 'authLogin 返回非 JSON: %s' % r.text[:200]}
    if data.get('retcode') != '000000':
        return {'ok': False, 'retmsg': 'authLogin 失败: %s %s' % (data.get('retcode'), data.get('retmsg'))}
    openid = data.get('openid') or ''
    userid = data.get('userid') or ''
    if not openid or not userid:
        return {'ok': False, 'retmsg': 'authLogin 未返回 openid/userid'}
    return {
        'ok': True,
        'openid': openid,
        'userid': userid,
        'schoolId': data.get('schoolId') or '',
        'studentNo': data.get('studentNo') or '',
        'auth': data,
    }


def _find_account_name(accounts, openid, userid):
    for name, acc in (accounts or {}).items():
        if acc.get('openid') == openid and acc.get('userid') == userid:
            return name
    return ''


def _auto_alias(openid, userid):
    tail = (openid or userid or 'unknown')[-6:]
    return 'wechat-%s' % tail


def sync_credential(dry_run=False, record=True, alias='', mask=False):
    """检测当前微信凭据；变化时切换 config 并把旧/新账号录入 accounts.json。"""
    cfg = _load_json(CFG_PATH, {})
    old_openid = cfg.get('openid', '')
    old_userid = cfg.get('userid', '')
    det = detect_current_credential()
    if not det.get('ok'):
        print('[失败] %s' % det.get('retmsg'))
        return {'ok': False, 'retmsg': det.get('retmsg')}

    new_openid, new_userid = det['openid'], det['userid']
    changed = (new_openid != old_openid) or (new_userid != old_userid)
    data = _load_json(ACCOUNTS_PATH, {'active': '', 'accounts': {}})
    accounts = data.setdefault('accounts', {})
    if not isinstance(accounts, dict):
        accounts = {}
        data['accounts'] = accounts

    old_name = _find_account_name(accounts, old_openid, old_userid)
    new_name = alias.strip() or _find_account_name(accounts, new_openid, new_userid)
    if not new_name:
        new_name = _auto_alias(new_openid, new_userid)

    result = {
        'ok': True, 'changed': changed, 'dry_run': bool(dry_run),
        'old_name': old_name, 'new_name': new_name,
        'old_openid': _mask(old_openid), 'old_userid': _mask(old_userid),
        'new_openid': _mask(new_openid), 'new_userid': _mask(new_userid),
        'schoolId': det.get('schoolId', ''), 'studentNo': det.get('studentNo', ''),
    }
    if mask:
        print('当前微信凭据: %s / %s' % (_mask(new_openid), _mask(new_userid)))
    else:
        print('当前微信凭据: %s / %s' % (new_openid, new_userid))
    if not changed:
        print('与当前 config 一致，无需切换。')
        if record:
            try:
                from . import db
                existing = db.get_account(new_openid)
                reg = db.register_account({'openid': new_openid, 'userid': new_userid,
                                           'schoolId': det.get('schoolId') or cfg.get('schoolId', ''),
                                           'alias': (existing or {}).get('alias') or '', 'active': False},
                                          source='credentials-sync', create_group_if_missing=False)
                if not reg.get('ok'):
                    print('[失败] 微信账号读取成功，但数据库注册失败: %s' % (reg.get('error') or reg.get('conflict')),
                          file=sys.stderr)
                    return {**result, 'ok': False, 'retmsg': '数据库注册失败', 'result': reg}
                if reg.get('created'):
                    from . import device_profiles
                    result['device_setup_required'] = device_profiles.ensure_setup_required(
                        new_openid, 'wmpf-account-ingest')
            except Exception as e:
                print('[失败] 微信账号读取成功，但数据库注册异常: %s' % e, file=sys.stderr)
                return {**result, 'ok': False, 'retmsg': '数据库注册异常: %s' % e}
        if record and old_openid and old_name != new_name:
            # 同一凭据但账号别名不同：只确保有账号记录并设为 active
            if not old_name:
                accounts[new_name] = {'openid': old_openid, 'userid': old_userid,
                                      'schoolId': cfg.get('schoolId', ''),
                                      'note': '自动同步（当前微信）',
                                      'updated': datetime.now().isoformat(timespec='seconds')}
                data['active'] = new_name
                if not dry_run:
                    _save_json(ACCOUNTS_PATH, data)
                    print('已录入账号: %s' % new_name)
        return result

    if dry_run:
        print('[dry-run] 检测到微信凭据与配置不同，未写入。旧账号: %s，新账号: %s' % (
            old_name or '(config)', new_name))
        return result

    now = datetime.now().isoformat(timespec='seconds')
    # 先完成 canonical 注册，失败时绝不写 config/accounts.json
    try:
        from . import db
        if record and old_openid and old_userid and not db._tombstoned(old_openid):
            try:
                db.register_account({'openid': old_openid, 'userid': old_userid,
                                     'schoolId': cfg.get('schoolId', ''),
                                     'alias': old_name or ''}, source='credentials-sync',
                                    create_group_if_missing=False)
            except Exception:
                pass
        reg = db.register_account({'openid': new_openid, 'userid': new_userid,
                                   'schoolId': det.get('schoolId') or cfg.get('schoolId', ''),
                                   'alias': new_name, 'note': '自动同步（当前微信）'},
                                  source='credentials-sync', create_group_if_missing=False)
        if not reg.get('ok'):
            print('[失败] 微信账号读取成功，但数据库注册失败: %s' % (reg.get('error') or reg.get('conflict')),
                  file=sys.stderr)
            return {**result, 'ok': False, 'retmsg': '数据库注册失败', 'result': reg}
        if record and reg.get('created'):
            from . import device_profiles
            result['device_setup_required'] = device_profiles.ensure_setup_required(
                new_openid, 'wmpf-account-ingest')
    except Exception as e:
        print('[失败] 微信账号读取成功，但数据库注册异常: %s' % e, file=sys.stderr)
        return {**result, 'ok': False, 'retmsg': '数据库注册异常: %s' % e}
    if record:
        if old_openid and old_userid and old_name != new_name:
            if not old_name:
                old_name = 'previous-%s' % (old_openid or old_userid)[-6:]
                while old_name in accounts:
                    old_name += 'x'
                accounts[old_name] = {'openid': old_openid, 'userid': old_userid,
                                      'schoolId': cfg.get('schoolId', ''),
                                      'note': '自动同步切换前的账号', 'updated': now}
        accounts[new_name] = {'openid': new_openid, 'userid': new_userid,
                              'schoolId': det.get('schoolId') or cfg.get('schoolId', ''),
                              'note': '自动同步（当前微信）', 'updated': now}
        data['active'] = new_name
        _save_json(ACCOUNTS_PATH, data)

    cfg['openid'] = new_openid
    cfg['userid'] = new_userid
    new_school = str(det.get('schoolId') or '')
    if not new_school:
        try:
            row = db.get_account(new_openid) or {}
            new_school = str(row.get('school_id') or '')
        except Exception:
            new_school = ''
    cfg['schoolId'] = new_school
    _save_json(CFG_PATH, cfg)
    try:
        db.set_active(new_openid)
        db.set_status(new_openid, 'last_sync', now)
        result['db'] = reg
    except Exception as e:
        print('[失败] 数据库 active/last_sync 写入异常: %s' % e, file=sys.stderr)
        return {**result, 'ok': False, 'retmsg': '数据库切换异常: %s' % e}

    try:
        from . import opsec
        opsec.audit_event('credentials_sync', {
            'changed': True,
            'new_alias': new_name,
            'old_tail': (old_openid or '')[-6:],
            'new_tail': (new_openid or '')[-6:],
            'record': bool(record),
        })
    except Exception:
        pass
    print('已切换: %s -> %s' % (old_name or '(config)', new_name))
    print('已写入: %s' % CFG_PATH)
    if record:
        print('账号已录入: %s（旧账号已保留，可用 sportrun account use 切回）' % new_name)
    if result.get('device_setup_required'):
        print('下一步必须完成设备选项解析: sportrun device resolve --account %s' % new_name)
    try:
        print(privacy.clear_clipboard())
    except Exception:
        pass
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sportrun creds', description='检测/同步当前登录微信的凭据')
    ap.add_argument('--sync', action='store_true', help='检测并同步（默认行为）')
    ap.add_argument('--detect', '--dry-run', dest='detect', action='store_true',
                    help='只检测并打印，不写文件')
    ap.add_argument('--name', default='', help='同步时新账号别名')
    ap.add_argument('--no-record', action='store_true', help='只更新 config，不写 accounts.json')
    ap.add_argument('--mask', action='store_true', help='打码显示当前微信/config 的 openid/userid（默认完整）')
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    if args.detect:
        det = detect_current_credential()
        if not det.get('ok'):
            print('[失败] %s' % det.get('retmsg'))
            return 1
        cfg = _load_json(CFG_PATH, {})
        if args.mask:
            print('当前微信: %s / %s' % (_mask(det['openid']), _mask(det['userid'])))
            print('config   : %s / %s' % (_mask(cfg.get('openid', '')), _mask(cfg.get('userid', ''))))
        else:
            print('当前微信: %s / %s' % (det['openid'], det['userid']))
            print('config   : %s / %s' % (cfg.get('openid', ''), cfg.get('userid', '')))
        same = det['openid'] == cfg.get('openid') and det['userid'] == cfg.get('userid')
        print('是否一致: %s' % ('是' if same else '否（执行 sportrun creds 可自动切换并录入）'))
        return 0
    result = sync_credential(dry_run=False, record=not args.no_record, alias=args.name, mask=args.mask)
    if not result.get('ok'):
        return 1
    if result.get('device_setup_required') and sys.stdin.isatty():
        from . import device_cli
        return device_cli.main(['resolve', '--account', result.get('new_name') or ''])
    return 0


if __name__ == '__main__':
    sys.exit(main())
