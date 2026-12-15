#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""group：账号分组成员关系（逻辑分组；账号身份仍以 openid 为主键）。"""
import argparse
import json
import sys

from . import db


def _out(obj, rc=0):
    print(json.dumps(obj, ensure_ascii=False, indent=1))
    return rc


def _confirm(prompt):
    if not sys.stdin.isatty():
        print('%s 需要显式 --yes（非交互模式）' % prompt, file=sys.stderr)
        return False
    try:
        return input('%s 输入 YES: ' % prompt).strip() == 'YES'
    except (EOFError, OSError):
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sportrun group', description='账号分组管理（逻辑分组，不删除账号）')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list', help='列出分组')
    p = sub.add_parser('show', help='查看分组及成员')
    p.add_argument('group')
    p = sub.add_parser('create', help='创建空分组')
    p.add_argument('group')
    p.add_argument('--note', default='')
    p = sub.add_parser('delete', help='删除空/非空分组（不删除账号）')
    p.add_argument('group')
    p.add_argument('--yes', action='store_true')
    p = sub.add_parser('add', help='把账号加入分组')
    p.add_argument('account')
    p.add_argument('group')
    p = sub.add_parser('remove', help='把账号从分组移除（不删除账号）')
    p.add_argument('account')
    p.add_argument('group')
    p = sub.add_parser('move', help='把账号从源分组移动到目标分组')
    p.add_argument('account')
    p.add_argument('--from', dest='src', required=True)
    p.add_argument('--to', dest='dst', required=True)
    p = sub.add_parser('import', help='把全部 active 账号或某分组的账号导入目标分组')
    p.add_argument('source', nargs='?', default='master')
    p.add_argument('--to', dest='dst', required=True)
    try:
        args = ap.parse_args(sys.argv[1:] if argv is None else argv)
        if not db.MASTER_PATH.exists():
            if args.cmd == 'list':
                return _out({'groups': [], 'count': 0})
            if args.cmd == 'show':
                print('[group] 数据库尚未创建', file=sys.stderr)
                return 2
            print('[group] 数据库尚未创建，不能写分组', file=sys.stderr)
            return 2
        if args.cmd == 'list':
            return _out({'groups': db.list_groups()})
        if args.cmd == 'show':
            group = db.get_group(args.group)
            rows = db.enumerate_accounts(args.group, include_archived=True)
            return _out({'group': group, 'accounts': rows, 'count': len(rows)})
        if args.cmd == 'create':
            return _out(db.create_group(args.group, args.note))
        if args.cmd == 'delete':
            if not args.yes:
                if not sys.stdin.isatty():
                    print('group delete 需要显式 --yes（非交互模式）', file=sys.stderr)
                    return 2
                if not _confirm('删除分组 %s（只删除成员关系，不删除账号）？' % args.group):
                    print('已取消。')
                    return 0
            return _out(db.delete_group(args.group))
        if args.cmd == 'add':
            return _out(db.add_account_to_group(args.account, args.group))
        if args.cmd == 'remove':
            return _out(db.remove_account_from_group(args.account, args.group))
        if args.cmd == 'move':
            return _out(db.move_account(args.account, args.src, args.dst))
        if args.cmd == 'import':
            return _out(db.import_accounts_to_group(args.source, args.dst))
    except ValueError as e:
        print('[group] %s' % e, file=sys.stderr)
        return 2
    except Exception as e:
        print('[group] 失败: %s' % e, file=sys.stderr)
        return 1
    return 2


if __name__ == '__main__':
    sys.exit(main())
