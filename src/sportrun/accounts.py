#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""账号管理：查看/切换多个测试账号（openid + userid）。

说明：
- 切换账号只是把目标账号的 openid/userid 写入 config/sportrun.json，所有命令沿用该身份；
- 账号必须是你本人有权限的测试账号；不提供任何获取他人 openid 的能力；
- 输出默认完整显示，可加 --mask 打码；凭据只存本机私密配置。
"""
import argparse, json, sys
from pathlib import Path

from .paths import ROOT
from .config import read_json_file
CONFIG = ROOT / 'config/sportrun.json'
ACCOUNTS = ROOT / 'config/accounts.json'



def _valid_identity(openid, userid):
    try:
        from . import db
        return bool(db._valid_openid(openid)) and bool(userid) and '*' not in str(userid) and '...' not in str(userid)
    except Exception:
        text = str(openid or '') + str(userid or '')
        return bool(openid and userid) and '*' not in text and '...' not in text


def _db_account(openid, userid='', school='', alias='', note='', active=None, device=None):
    try:
        from . import db
        info = db.register_account({'openid': openid, 'userid': userid, 'schoolId': school or '',
                                    'alias': alias or '', 'note': note or '', 'active': active},
                                   source='account-cli')
        if not info.get('ok'):
            print('[account] 数据库注册失败: %s' % (info.get('error') or info.get('conflict')),
                  file=sys.stderr)
            return None
        if active:
            db.set_active(openid)
        if device:
            current = db.get_account(openid) or {}
            try:
                extra = json.loads(current.get('extra') or '{}')
            except Exception:
                extra = {}
            if not isinstance(extra, dict):
                extra = {}
            extra['device'] = dict(device)
            db.set_account(openid, {'extra': extra})
        return info
    except Exception as e:
        print('[account] 数据库注册异常: %s' % e, file=sys.stderr)
        return None


def mask(v):
    from . import privacy
    return privacy.mask_text(str(v or ''))


def _load_config():
    try:
        return read_json_file(CONFIG)
    except Exception:
        return {}


def _save_config(cfg):
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')


def load_accounts():
    try:
        return read_json_file(ACCOUNTS)
    except Exception:
        return {'active': '', 'accounts': {}}


def save_accounts(data):
    ACCOUNTS.parent.mkdir(parents=True, exist_ok=True)
    ACCOUNTS.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def current():
    cfg = _load_config()
    data = load_accounts()
    return {'active': data.get('active') or '(config)',
            'openid': cfg.get('openid', ''),
            'userid': cfg.get('userid', ''),
            'schoolId': cfg.get('schoolId', ''),
            'campus_default': cfg.get('campus_default', 'shangchuan')}


def activate(name):
    data = load_accounts()
    acc = (data.get('accounts') or {}).get(name)
    if not acc:
        print('账号不存在: %s' % name)
        return 2
    if not _valid_identity(acc.get('openid'), acc.get('userid')):
        print('账号无效或已打码，拒绝切换: %s' % name, file=sys.stderr)
        return 2
    reg = _db_account(acc.get('openid', ''), acc.get('userid', ''), acc.get('schoolId', ''),
                      name, acc.get('note', ''), active=False)
    if not reg:
        print('数据库注册失败，未切换账号: %s' % name, file=sys.stderr)
        return 1
    from . import db
    try:
        db.switch_account(acc.get('openid', ''), cfg_path=CONFIG, accounts_path=ACCOUNTS)
    except Exception as e:
        print('切换失败: %s' % e, file=sys.stderr)
        return 1
    cfg = _load_config()
    try:
        from . import privacy, opsec
        privacy.harden_config()
        opsec.audit_event('account_switch', {'name': name})
    except Exception:
        pass
    print('已切换到账号: %s (%s / %s)' % (name, cfg.get('openid') or '', cfg.get('userid') or ''))
    return 0


def _resolve_device_args(args):
    """解析 account set 的账号级设备覆盖；部分字段/非法组合显式失败。"""
    from . import device, opsec
    profile_name = getattr(args, 'device_profile', '') or ''
    brand = getattr(args, 'device_brand', '') or ''
    model = getattr(args, 'device_model', '') or ''
    ua = getattr(args, 'device_ua', '') or ''
    if profile_name:
        if brand or model or ua:
            print('--device-profile 不能与 --device-brand/model/ua 同时使用', file=sys.stderr)
            return None
        preset = next((p for p in opsec.PROFILE_PRESETS if p['name'] == profile_name), None)
        if not preset:
            print('未知设备预设: %s' % profile_name, file=sys.stderr)
            return None
        brand, model, ua = preset['brand'], preset['model'], preset['ua']
    elif brand or model or ua:
        if not (brand and model and ua):
            print('账号设备覆盖必须同时提供 brand/model/ua（或使用 --device-profile）', file=sys.stderr)
            return None
    else:
        return None
    try:
        p = device.build_profile(brand, model, ua)
    except Exception as e:
        print('设备配置无效: %s' % e, file=sys.stderr)
        return None
    return p.as_dict()


def cmd_set(args):
    if not args.openid or not args.userid:
        print('用法: sportrun account set --openid <OPENID> --userid <USERID> [--name 别名] [--school SH001005]')
        return 2
    if not _valid_identity(args.openid, args.userid):
        print('拒绝写入打码/占位账号: %s / %s' % (args.openid, args.userid), file=sys.stderr)
        return 2
    name = args.name or ('acct-%s' % args.userid[-4:] if args.userid else 'default')
    school = args.school or ''
    device = _resolve_device_args(args)
    if device is None and any(getattr(args, k, None) for k in
                             ('device_profile', 'device_brand', 'device_model', 'device_ua')):
        return 2
    if not _db_account(args.openid, args.userid, school, name, args.note or '', active=False,
                       device=device):
        print('数据库注册失败，未写入 config/accounts.json', file=sys.stderr)
        return 1
    data = load_accounts()
    data.setdefault('accounts', {})[name] = {
        'openid': args.openid, 'userid': args.userid,
        'schoolId': school,
        'note': args.note or '',
    }
    save_accounts(data)
    from . import db
    db.switch_account(args.openid, cfg_path=CONFIG, accounts_path=ACCOUNTS)
    try:
        from . import privacy, opsec
        privacy.harden_config()
        opsec.audit_event('account_set', {'name': name})
    except Exception:
        pass
    print('已保存并切换账号: %s (%s / %s)' % (name, args.openid, args.userid))
    return 0


def _canonical_rows(group=None, mask=False):
    from . import db, privacy
    rows = db.enumerate_accounts(group)
    out = []
    for row in rows:
        item = dict(row)
        item['groups'] = [m['group_name'] for m in db.group_memberships(row['openid'])]
        if mask:
            item['openid'] = privacy.mask_text(item.get('openid', ''))
            item['userid'] = privacy.mask_text(item.get('userid', ''))
        out.append(item)
    return out


def cmd_list(args):
    from . import db
    if getattr(args, 'saved', False):
        data = load_accounts()
        active = data.get('active') or ''
        use_mask = bool(getattr(args, 'mask', False))
        print('%-16s %-12s %-12s %s' % ('名称', 'openid', 'userid', '备注'))
        print('-' * 64)
        for name, acc in (data.get('accounts') or {}).items():
            flag = ' *' if name == active else ''
            print('%-16s %-12s %-12s %s%s' % (name, _display(acc.get('openid'), use_mask),
                                              _display(acc.get('userid'), use_mask),
                                              acc.get('note', ''), flag))
        return 0
    if not db.MASTER_PATH.exists():
        print(json.dumps({'accounts': [], 'count': 0, 'group': getattr(args, 'group', None)},
                         ensure_ascii=False, indent=1))
        return 0
    try:
        rows = _canonical_rows(getattr(args, 'group', None), bool(getattr(args, 'mask', False)))
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    print(json.dumps({'group': getattr(args, 'group', None), 'accounts': rows, 'count': len(rows)},
                     ensure_ascii=False, indent=1))
    return 0

def cmd_use(args):
    return activate(args.name)


def cmd_import(args):
    p = Path(args.file)
    if not p.exists():
        print('文件不存在: %s' % p)
        return 2
    try:
        data = read_json_file(p)
    except Exception as e:
        print('解析失败: %s' % e)
        return 2
    items = data.get('accounts') if isinstance(data, dict) and 'accounts' in data else {
        data.get('name') or ('acct-%s' % str(data.get('userid', ''))[-4:]): data}
    store = load_accounts()
    for name, acc in items.items():
        if not acc.get('openid') or not acc.get('userid'):
            print('跳过 %s: 缺少 openid/userid' % name)
            continue
        if not _valid_identity(acc.get('openid'), acc.get('userid')):
            print('跳过 %s: 打码/占位账号' % name, file=sys.stderr)
            continue
        store.setdefault('accounts', {})[name] = {
            'openid': acc['openid'], 'userid': acc['userid'],
            'schoolId': acc.get('schoolId', _load_config().get('schoolId', 'SH001005')),
            'note': acc.get('note', ''),
        }
    failed = []
    for name, acc in list((store.get('accounts') or {}).items()):
        if not _db_account(acc.get('openid', ''), acc.get('userid', ''), acc.get('schoolId', ''),
                           name, acc.get('note', ''), active=(store.get('active') == name)):
            failed.append(name)
    save_accounts(store)
    if failed:
        print('数据库注册失败: %s' % ', '.join(failed), file=sys.stderr)
        return 1
    print('已导入 %d 个账号' % len(store.get('accounts') or {}))
    return 0


def cmd_delete(args):
    from . import db
    data = load_accounts()
    name = args.name
    openid = ''
    for n, acc in list((data.get('accounts') or {}).items()):
        if n == name or acc.get('openid') == name:
            openid = acc.get('openid', '')
            break
    if not openid:
        try:
            openid = db.resolve_account(name)['openid']
        except ValueError:
            print('账号不存在: %s' % name, file=sys.stderr)
            return 2
    try:
        db.delete_account(openid)
    except Exception as e:
        print('数据库删除失败: %s' % e, file=sys.stderr)
        return 1
    for n, acc in list((data.get('accounts') or {}).items()):
        if acc.get('openid') == openid:
            del data['accounts'][n]
    active_name = data.get('active') or ''
    was_active = bool(active_name and ((data.get('accounts') or {}).get(active_name) is None))
    if was_active:
        data['active'] = ''
    save_accounts(data)
    if was_active:
        cfg = _load_config()
        cfg.pop('openid', None); cfg.pop('userid', None); cfg.pop('schoolId', None)
        _save_config(cfg)
        db.clear_active()
    print('已删除账号: %s' % (openid or name))
    return 0

def _display(value, use_mask):
    return mask(value) if use_mask else str(value or '')


def cmd_show(args):
    use_mask = bool(getattr(args, 'mask', False))
    query = getattr(args, 'openid', '') or ''
    if query:
        from . import db, privacy
        if not db.MASTER_PATH.exists():
            print('数据库尚未创建', file=sys.stderr)
            return 2
        try:
            row = db.resolve_account(query)
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 2
        out = dict(row)
        out['groups'] = [m['group_name'] for m in db.group_memberships(row['openid'])]
        if use_mask:
            out['openid'] = privacy.mask_text(out.get('openid', ''))
            out['userid'] = privacy.mask_text(out.get('userid', ''))
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0
    cur = current()
    print(json.dumps({'active': cur['active'], 'openid': _display(cur['openid'], use_mask),
                      'userid': _display(cur['userid'], use_mask),
                      'schoolId': cur['schoolId'], 'campus_default': cur['campus_default']},
                     ensure_ascii=False, indent=1))
    return 0


def cmd_discover(args):
    try:
        from . import credentials, db, privacy
        det = credentials.detect_current_credential(timeout=args.timeout)
        if not det.get('ok'):
            print(json.dumps({'ok': False, 'error': det.get('retmsg') or '微信账号发现失败'},
                             ensure_ascii=False, indent=1), file=sys.stderr)
            return 1
        group = args.group or db.DEFAULT_GROUP
        result = db.register_account(det, group=group, source='wechat-discover',
                                     create_group_if_missing=bool(args.create_group))
        if args.activate and result.get('ok'):
            db.switch_account(det['openid'])
        if args.mask:
            result['openid'] = privacy.mask_text(result.get('openid', ''))
            result['userid'] = privacy.mask_text(det.get('userid', ''))
        else:
            result['userid'] = det.get('userid', '')
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return 0 if result.get('ok') else 1
    except ValueError as e:
        print(json.dumps({'ok': False, 'error': str(e)}, ensure_ascii=False, indent=1), file=sys.stderr)
        return 2
    except Exception as e:
        print(json.dumps({'ok': False, 'error': '存储/发现失败: %s' % e},
                         ensure_ascii=False, indent=1), file=sys.stderr)
        return 1


def cmd_canonical_list(args):
    return cmd_list(args)

def cmd_archive(args):
    from . import db
    try:
        result = db.archive_account(args.name, archived=not getattr(args, 'restore', False))
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return 0
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    except Exception as e:
        print('归档失败: %s' % e, file=sys.stderr)
        return 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sportrun account', description='账号查看/切换/导入（仅限本人有权限的测试账号）')
    sub = ap.add_subparsers(dest='cmd')
    p_show = sub.add_parser('show', help='查看当前/canonical 账号（默认完整显示）')
    p_show.add_argument('--openid', default='', help='按 openid/别名查询主库 canonical 账号')
    p_show.add_argument('--mask', action='store_true', help='打码显示 openid/userid（默认完整）')
    sp = sub.add_parser('set', help='保存并切换账号')
    sp.add_argument('--openid', required=True)
    sp.add_argument('--userid', required=True)
    sp.add_argument('--name', default='')
    sp.add_argument('--school', default='')
    sp.add_argument('--note', default='')
    sp.add_argument('--device-profile', default='', help='账号级设备预设（如 xiaomi-m2012k11ac）')
    sp.add_argument('--device-brand', default='')
    sp.add_argument('--device-model', default='')
    sp.add_argument('--device-ua', default='')
    p_list = sub.add_parser('list', help='列出 canonical active 账号')
    p_list.add_argument('--group', default='', help='只列指定逻辑分组的账号')
    p_list.add_argument('--canonical', action='store_true', help='兼容旧参数（单库下即默认行为）')
    p_list.add_argument('--saved', action='store_true', help='查看旧 accounts.json 镜像（legacy）')
    p_list.add_argument('--mask', action='store_true', help='打码显示 openid/userid（默认完整）')
    up = sub.add_parser('use', help='切换到已保存账号')
    up.add_argument('name')
    imp = sub.add_parser('import', help='从 JSON 导入账号')
    imp.add_argument('file')
    disc = sub.add_parser('discover', help='从当前微信发现账号并注册到主库/分组')
    disc.add_argument('--group', default='', help='目标分组（默认 default）')
    disc.add_argument('--activate', action='store_true', help='同时切换当前 config 身份')
    disc.add_argument('--create-group', action='store_true', help='目标分组不存在时自动创建')
    disc.add_argument('--timeout', type=int, default=60)
    disc.add_argument('--mask', action='store_true')
    dl = sub.add_parser('delete', help='删除 canonical 账号（tombstone）')
    dl.add_argument('name')
    arch = sub.add_parser('archive', help='归档账号（不删除历史）')
    arch.add_argument('name')
    arch.add_argument('--restore', action='store_true', help='恢复归档')
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    cmd = args.cmd or 'show'
    if cmd == 'set':
        return cmd_set(args)
    if cmd == 'list':
        return cmd_list(args)
    if cmd == 'use':
        return cmd_use(args)
    if cmd == 'import':
        return cmd_import(args)
    if cmd == 'delete':
        return cmd_delete(args)
    if cmd == 'archive':
        return cmd_archive(args)
    if cmd == 'discover':
        return cmd_discover(args)
    return cmd_show(args)


if __name__ == '__main__':
    sys.exit(main())