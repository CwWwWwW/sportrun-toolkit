#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""账号管理：查看/切换多个测试账号（openid + userid）。

说明：
- 切换账号只是把目标账号的 openid/userid 写入 config/sportrun.json，所有命令沿用该身份；
- 账号必须是你本人有权限的测试账号；不提供任何获取他人 openid 的能力；
- 输出默认脱敏；凭据只存本机私密配置。
"""
import argparse, json, sys
from pathlib import Path

from .paths import ROOT
CONFIG = ROOT / 'config/sportrun.json'
ACCOUNTS = ROOT / 'config/accounts.json'



def _valid_identity(openid, userid):
    text = str(openid or '') + str(userid or '')
    return bool(openid and userid) and '*' not in text and '...' not in text


def _db_account(openid, userid='', school='', alias='', note='', active=None):
    try:
        from . import db
        info = db.ensure_account(openid, userid, school or '', alias or '', note or '',
                                 active=active, source='account-cli')
        if active:
            db.set_active(openid)
        return info
    except Exception:
        return None


def mask(v):
    from . import privacy
    return privacy.mask_text(str(v or ''))


def _load_config():
    try:
        return json.loads(CONFIG.read_text(encoding='utf-8'))
    except Exception:
        return {}


def _save_config(cfg):
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')


def load_accounts():
    try:
        return json.loads(ACCOUNTS.read_text(encoding='utf-8'))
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
    cfg = _load_config()
    cfg['openid'] = acc.get('openid', cfg.get('openid'))
    cfg['userid'] = acc.get('userid', cfg.get('userid'))
    if acc.get('schoolId'):
        cfg['schoolId'] = acc['schoolId']
    _save_config(cfg)
    data['active'] = name
    save_accounts(data)
    _db_account(acc.get('openid', ''), acc.get('userid', ''), acc.get('schoolId', ''),
                name, acc.get('note', ''), active=True)
    try:
        from . import privacy, opsec
        privacy.harden_config()
        opsec.audit_event('account_switch', {'name': name})
    except Exception:
        pass
    print('已切换到账号: %s (%s / %s)' % (name, cfg.get('openid') or '', cfg.get('userid') or ''))
    return 0


def cmd_set(args):
    if not args.openid or not args.userid:
        print('用法: sportrun account set --openid <OPENID> --userid <USERID> [--name 别名] [--school SH001005]')
        return 2
    if not _valid_identity(args.openid, args.userid):
        print('拒绝写入打码/占位账号: %s / %s' % (args.openid, args.userid), file=sys.stderr)
        return 2
    name = args.name or ('acct-%s' % args.userid[-4:] if args.userid else 'default')
    data = load_accounts()
    data.setdefault('accounts', {})[name] = {
        'openid': args.openid, 'userid': args.userid,
        'schoolId': args.school or _load_config().get('schoolId', 'SH001005'),
        'note': args.note or '',
    }
    data['active'] = name
    save_accounts(data)
    cfg = _load_config()
    cfg['openid'] = args.openid
    cfg['userid'] = args.userid
    if args.school:
        cfg['schoolId'] = args.school
    _save_config(cfg)
    _db_account(args.openid, args.userid, cfg.get('schoolId', ''), name, args.note or '', active=True)
    try:
        from . import privacy, opsec
        privacy.harden_config()
        opsec.audit_event('account_set', {'name': name})
    except Exception:
        pass
    print('已保存并切换账号: %s (%s / %s)' % (name, args.openid, args.userid))
    return 0


def cmd_list(args):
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
    if not data.get('accounts'):
        cfg = _load_config()
        print('(暂无已保存账号；当前身份来自 config/sportrun.json: %s / %s)' % (
            _display(cfg.get('openid'), use_mask), _display(cfg.get('userid'), use_mask)))
    return 0


def cmd_use(args):
    return activate(args.name)


def cmd_import(args):
    p = Path(args.file)
    if not p.exists():
        print('文件不存在: %s' % p)
        return 2
    try:
        data = json.loads(p.read_text(encoding='utf-8'))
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
    save_accounts(store)
    for name, acc in (store.get('accounts') or {}).items():
        _db_account(acc.get('openid', ''), acc.get('userid', ''), acc.get('schoolId', ''),
                    name, acc.get('note', ''), active=(store.get('active') == name))
    print('已导入 %d 个账号' % len(store.get('accounts') or {}))
    return 0


def cmd_delete(args):
    data = load_accounts()
    if args.name in (data.get('accounts') or {}):
        acc = data['accounts'][args.name]
        del data['accounts'][args.name]
        was_active = data.get('active') == args.name
        if was_active:
            data['active'] = ''
        save_accounts(data)
        try:
            from . import db
            if acc.get('openid') and db._owner_of(acc['openid']):
                db.delete_account(acc['openid'])
        except Exception:
            pass
        if was_active:
            remain = list((data.get('accounts') or {}).keys())
            if remain:
                activate(remain[0])
            else:
                cfg = _load_config()
                cfg.pop('openid', None)
                cfg.pop('userid', None)
                _save_config(cfg)
                try:
                    from . import db
                    db.clear_active()
                except Exception:
                    pass
        print('已删除账号: %s' % args.name)
        return 0
    print('账号不存在: %s' % args.name)
    return 2


def _display(value, use_mask):
    return mask(value) if use_mask else str(value or '')


def cmd_show(args):
    cur = current()
    use_mask = bool(getattr(args, 'mask', False))
    print(json.dumps({'active': cur['active'], 'openid': _display(cur['openid'], use_mask),
                      'userid': _display(cur['userid'], use_mask),
                      'schoolId': cur['schoolId'], 'campus_default': cur['campus_default']},
                     ensure_ascii=False, indent=1))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sportrun account', description='账号查看/切换/导入（仅限本人有权限的测试账号）')
    sub = ap.add_subparsers(dest='cmd')
    p_show = sub.add_parser('show', help='查看当前账号（默认完整显示）')
    p_show.add_argument('--mask', action='store_true', help='打码显示 openid/userid（默认完整）')
    sp = sub.add_parser('set', help='保存并切换账号')
    sp.add_argument('--openid', required=True)
    sp.add_argument('--userid', required=True)
    sp.add_argument('--name', default='')
    sp.add_argument('--school', default='')
    sp.add_argument('--note', default='')
    p_list = sub.add_parser('list', help='列出已保存账号（默认完整显示）')
    p_list.add_argument('--mask', action='store_true', help='打码显示 openid/userid（默认完整）')
    up = sub.add_parser('use', help='切换到已保存账号')
    up.add_argument('name')
    imp = sub.add_parser('import', help='从 JSON 导入账号')
    imp.add_argument('file')
    dl = sub.add_parser('delete', help='删除已保存账号')
    dl.add_argument('name')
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
    return cmd_show(args)


if __name__ == '__main__':
    sys.exit(main())
