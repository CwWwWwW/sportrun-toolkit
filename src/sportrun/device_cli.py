#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Option-only device resolver CLI.

The interactive tree always uses finite catalog options. Raw brand/model/UA
input and HAR/unknown-device recovery paths are intentionally absent.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import config as config_mod
from . import db
from . import device
from . import device_catalog
from . import device_profiles
from . import device_resolver
from . import proxy_bridge


PAGE_SIZE = 20


def _json_out(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _choose(title: str, options: list[dict], *, input_fn=input, output_fn=print,
            page_size: int = PAGE_SIZE) -> dict:
    """Choose one finite catalog option. No arbitrary text is accepted as a value."""
    page = 0
    while True:
        pages = max(1, (len(options) + page_size - 1) // page_size)
        page = max(0, min(page, pages - 1))
        start = page * page_size
        chunk = options[start:start + page_size]
        lines = ['\n' + title]
        if not options:
            lines.append('  [暂未收录] 当前目录没有可用选项')
        else:
            for idx, opt in enumerate(chunk, start=1):
                lines.append('  [%d] %s' % (idx, opt['label']))
            if pages > 1:
                lines.append('  第 %d/%d 页' % (page + 1, pages))
                controls = []
                if page > 0:
                    controls.append('[p] 上一页')
                if page < pages - 1:
                    controls.append('[n] 下一页')
                lines.append('  ' + '  '.join(controls))
        lines.append('  [b] 返回上一级    [x] 暂未收录并退出')
        output_fn('\n'.join(lines))
        try:
            raw = str(input_fn('请输入选项: ')).strip().lower()
        except (EOFError, OSError):
            return {'action': 'needs_input'}
        if raw in ('b', 'back'):
            return {'action': 'back'}
        if raw in ('x', 'exit', 'q'):
            return {'action': 'exit'}
        if raw == 'n' and page < pages - 1:
            page += 1
            continue
        if raw == 'p' and page > 0:
            page -= 1
            continue
        if raw.isdigit():
            number = int(raw)
            if 1 <= number <= len(chunk):
                return {'action': 'select', **chunk[number - 1]}
        output_fn('无效选项。请输入列表中的编号，或 p/n/b/x。')


def select_entry_interactive(*, input_fn=input, output_fn=print) -> dict:
    """Run the finite option tree and return the selected catalog entry."""
    catalog = device_catalog.load_catalog()
    state = {'stage': 'platform', 'platform': '', 'brand': '', 'series': '', 'marketing': ''}
    while True:
        stage = state['stage']
        if stage == 'platform':
            result = _choose('选择设备平台', device_catalog.platform_options(), input_fn=input_fn, output_fn=output_fn)
        elif stage == 'brand':
            options = device_catalog.selection_options(state['platform'])
            result = _choose('选择 %s 品牌/Build.BRAND' % device_catalog.PLATFORM_LABELS[state['platform']], options, input_fn=input_fn, output_fn=output_fn)
        elif stage == 'series':
            options = device_catalog.selection_options(state['platform'], brand=state['brand'])
            result = _choose('选择 %s 系列' % state['brand'], options, input_fn=input_fn, output_fn=output_fn)
        elif stage == 'model':
            options = device_catalog.selection_options(state['platform'], brand=state['brand'], series=state['series'])
            result = _choose('选择营销机型', options, input_fn=input_fn, output_fn=output_fn)
        elif stage == 'variant':
            if state['platform'] == 'diagnostic':
                options = [{'id': e.option_id, 'label': e.marketing_name} for e in catalog.entries_for('diagnostic')]
            else:
                options = device_catalog.selection_options(
                    state['platform'], brand=state['brand'], series=state['series'], marketing_name=state['marketing'])
                catalog_rows = [opt['entry'] for opt in options if opt.get('entry')]
                candidate_count = len(catalog.candidates_for_entries(catalog_rows, state['platform']))
                if state['platform'] == 'android' and 1 <= len(catalog_rows) <= 4 and candidate_count <= 4:
                    options.append({
                        'id': '__auto_catalog__',
                        'label': '由系统按目录顺序只读验证以上 %d 个精确字段候选' % candidate_count,
                        'entries': catalog_rows,
                    })
            title = '确认机型/地区版本/原生型号字段'
            if state['platform'] == 'diagnostic':
                title = '选择诊断环境'
            elif state['platform'] == 'android':
                title += '（地区未区分时请优先选精确 BUILD.MODEL）'
            result = _choose(title, options, input_fn=input_fn, output_fn=output_fn)
        else:
            return {'status': 'needs_more_information', 'next_action': '返回设备选项树'}

        action = result.get('action')
        if action == 'exit':
            return {'status': 'needs_more_information', 'next_action': '暂未收录：不提供自由文本输入，请更新设备目录后重试'}
        if action == 'needs_input':
            return {'status': 'needs_device_resolution', 'next_action': '在交互终端运行 sportrun device resolve --account <别名>'}
        if action == 'back':
            if stage == 'platform':
                return {'status': 'needs_more_information', 'next_action': '已退出设备选项树'}
            state['stage'] = {
                'brand': 'platform', 'series': 'brand', 'model': 'series', 'variant': 'model',
            }[stage]
            continue

        option_id = result.get('id', '')
        if stage == 'platform':
            state['platform'] = option_id
            if option_id == 'diagnostic':
                state['brand'] = state['series'] = state['marketing'] = ''
                state['stage'] = 'variant'
            elif option_id == 'ohos' and not catalog.entries_for('ohos'):
                # Keep the platform visible; show the explicit empty-catalog choices.
                state['brand'] = state['series'] = state['marketing'] = ''
                state['stage'] = 'brand'
            else:
                state['stage'] = 'brand'
        elif stage == 'brand':
            state['brand'] = option_id
            if state['brand'] in ('HUAWEI', 'HONOR') and state['platform'] == 'android':
                output_fn(
                    '[说明] HUAWEI/HONOR 的 Android 行仅走 Android 兼容微信字段路径；'
                    'HarmonyOS 原生 bridge 未核验字段不会在这里猜测。'
                )
            state['stage'] = 'series'
        elif stage == 'series':
            state['series'] = option_id
            state['stage'] = 'model'
        elif stage == 'model':
            state['marketing'] = option_id
            state['stage'] = 'variant'
            rows = device_catalog.selection_options(
                state['platform'], brand=state['brand'], series=state['series'], marketing_name=state['marketing'])
            if state['platform'] == 'ios' and len(rows) == 1:
                entry = rows[0].get('entry')
                if entry is not None:
                    return {'status': 'selected', 'entry': entry, 'entries': [entry], 'platform': state['platform']}
        elif stage == 'variant':
            auto_entries = result.get('entries')
            if action == 'select' and auto_entries:
                return {'status': 'selected', 'entry': auto_entries[0], 'entries': list(auto_entries), 'platform': state['platform']}
            if option_id not in catalog.by_id:
                return {'status': 'needs_more_information', 'next_action': '目录条目无效'}
            entry = catalog.entry(option_id)
            return {'status': 'selected', 'entry': entry, 'entries': [entry], 'platform': state['platform']}


def _probe_account(account: dict) -> dict:
    return {'openid': str(account.get('openid') or ''), 'userid': str(account.get('userid') or '')}


def _get_account(account_ref: str) -> dict:
    if not db.MASTER_PATH.exists():
        raise ValueError('数据库尚未创建；请先通过 WMPF/creds 录入账号')
    return db.resolve_account(account_ref)


def resolve_account_device(account_ref: str, *, interactive: bool = True,
                           input_fn=input, output_fn=print, transport=None,
                           verify_fn=None, is_tty=None) -> tuple[dict, int]:
    row = _get_account(account_ref)
    openid = row['openid']
    state = device_profiles.get_state(openid)
    active = device.from_verified_profiles(row)
    if active is not None and not state['device_setup_required']:
        reuse = {
            'status': 'verified',
            'profile': {
                'profile_id': state.get('active_device_profile_id'),
                'brand': active.brand,
                'model': active.model,
                'platform_family': active.platform_family,
            },
            'tested_candidates': [],
            'next_action': '已存在有效设备档案，直接复用',
        }
        tty = sys.stdin.isatty() if is_tty is None else bool(is_tty)
        if not interactive or not tty:
            return reuse, 0
        choice = _choose(
            '检测到已验证设备 %s / %s；服务端通常只保留最先确认的两个设备' % (active.brand, active.model),
            [
                {'id': 'reuse', 'label': '使用当前设备档案（不发送请求）'},
                {'id': 'verify_new', 'label': '只读验证目录中的另一台设备'},
            ],
            input_fn=input_fn,
            output_fn=output_fn,
        )
        if choice.get('action') == 'select' and choice.get('id') == 'reuse':
            return reuse, 0
        if choice.get('action') != 'select':
            return {
                'status': 'cancelled',
                'tested_candidates': [],
                'next_action': '保留当前设备档案，未发起只读验证',
            }, 2
        # verify_new intentionally continues into the finite catalog tree.
    tty = sys.stdin.isatty() if is_tty is None else bool(is_tty)
    if not interactive or not tty:
        return {
            'status': 'needs_device_resolution',
            'tested_candidates': [],
            'next_action': 'sportrun device resolve --account %s' % account_ref,
        }, 2
    selected = select_entry_interactive(input_fn=input_fn, output_fn=output_fn)
    if selected.get('status') != 'selected':
        return selected, 2
    platform = selected['platform']
    catalog = device_catalog.load_catalog()
    entries = list(selected.get('entries') or [selected['entry']])
    candidates = catalog.candidates_for_entries(entries, platform)
    if candidates and candidates[0].diagnostic_only:
        result = {
            'status': 'diagnostic_only',
            'diagnostic': candidates[0].__dict__ if candidates else {},
            'tested_candidates': [],
            'next_action': '诊断环境不写入账号设备档案，不调用 getHome',
        }
        return result, 1
    cfg = config_mod.load_strict()
    probe_account = _probe_account(row)
    if verify_fn is not None:
        result = verify_fn(cfg, probe_account, candidates)
    else:
        result = device_resolver.verify_candidates(
            cfg, probe_account, candidates, transport=transport, persist=True,
            warning_fn=output_fn)
    tested = result.get('tested_candidates') or []
    got_service_000000 = any(
        isinstance(item, dict) and str(item.get('retcode') or '') == '000000'
        for item in tested
    )
    if result.get('status') == 'verified' and got_service_000000:
        snapshot = proxy_bridge.summary()
        if snapshot.get('status') == 'provisional':
            proxy_bridge.activate_after_device()
    return result, (0 if result.get('status') == 'verified' else 1)


def cmd_resolve(args) -> int:
    try:
        proxy_bridge.require_scope('device')
    except proxy_bridge.ProxyGateError as exc:
        result = {'status': exc.status, 'reason': exc.reason, 'next_action': exc.next_action}
        _json_out(result) if args.json else print('[失败] %s；下一步: %s' % (exc, exc.next_action), file=sys.stderr)
        return 2
    try:
        result, code = resolve_account_device(
            args.account,
            interactive=not args.non_interactive,
            output_fn=(lambda x: print(x, file=sys.stderr)) if args.json else print,
        )
    except device.DeviceConfigError as exc:
        _json_out({'status': 'error', 'error': str(exc)}) if args.json else print('[失败] %s' % exc, file=sys.stderr)
        return 2
    except proxy_bridge.ProxyGateError as exc:
        result = {'status': exc.status, 'reason': exc.reason, 'next_action': exc.next_action}
        _json_out(result) if args.json else print('[失败] %s' % exc, file=sys.stderr)
        return 2
    except Exception as exc:
        _json_out({'status': 'error', 'error': str(exc)}) if args.json else print('[失败] %s' % exc, file=sys.stderr)
        return 1
    json_mode = bool(args.json or args.non_interactive or not sys.stdin.isatty())
    if json_mode:
        _json_out(result)
    else:
        print('状态: %s' % result.get('status'))
        for item in result.get('tested_candidates') or []:
            print('  验证: %s / %s -> %s %s' % (item.get('brand'), item.get('model'), item.get('retcode'), item.get('retmsg') or ''))
        if result.get('profile'):
            print('已保存设备: %s / %s' % (result['profile'].get('brand'), result['profile'].get('model')))
            if result.get('third_device_warning'):
                print('[警告] 本地已有两个已验证设备；本次仍由服务端返回 000000。')
        if result.get('next_action'):
            print('下一步: %s' % result['next_action'])
    return code


def cmd_list(args) -> int:
    try:
        row = _get_account(args.account)
        state = device_profiles.get_state(row['openid'])
        state['count_verified'] = device_profiles.count_verified(row['openid'])
        _json_out(state)
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 2


def cmd_show(args) -> int:
    try:
        row = _get_account(args.account)
        state = device_profiles.get_state(row['openid'])
        if args.profile_id:
            hit = next((p for p in state['profiles'] if p.get('profile_id') == args.profile_id), None)
            if not hit:
                raise ValueError('设备档案不存在: %s' % args.profile_id)
            _json_out(hit)
        else:
            _json_out(state)
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 2


def cmd_use(args) -> int:
    try:
        row = _get_account(args.account)
        record = device_profiles.activate_profile(row['openid'], args.profile_id)
        _json_out({'status': 'activated', 'profile': record})
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 2


def cmd_catalog_list(args) -> int:
    catalog = device_catalog.load_catalog()
    android_rows = catalog.entries_for('android')
    platforms = {}
    for platform, label in device_catalog.PLATFORM_LABELS.items():
        rows = catalog.entries_for(platform)
        platforms[platform] = {
            'label': label,
            'eligible_entries': len(rows),
            'brands': len(catalog.brands(platform)),
        }
    out = {
        'platforms': platforms,
        'catalog_metadata': {
            'counts': catalog.metadata.get('counts') or {},
            'sources': [
                {k: s.get(k) for k in ('name', 'url', 'license', 'commit', 'sha256', 'bytes') if s.get(k)}
                for s in catalog.metadata.get('sources') or []
            ],
            'ios_unknown_map_count': catalog.metadata.get('ios_unknown_map_count'),
        },
        'ohos_deferred_entries': len(catalog.deferred_ohos),
        'android_deferred_unverified_brand_entries': len(catalog.deferred_android_unverified),
        'evidence_summary': {
            'android_source_backed_model_entries': len(android_rows),
            'android_multi_brand_candidate_entries': sum(
                1 for row in android_rows if len(row.brand_candidates) > 1
            ),
            'android_region_undistinguished_entries': sum(
                1 for row in android_rows if row.region_label == '地区未在来源中区分'
            ),
            'android_os_compatibility_ambiguous_entries': sum(
                1 for row in android_rows if row.os_family == 'android_or_ohos'
            ),
            'runtime_brand_verified_before_getHome': 0,
            'note': ('目录候选不是已捕获的真机属性；最终 brand/model 由只读 getHome 的 000000 验证。'
                     'deferred、地区未知和 OS 兼容性未知不等于已验证覆盖。'),
        },
    }
    if args.platform:
        selected = {'platform': args.platform, **platforms.get(args.platform, {})}
        if args.platform == 'android':
            selected['evidence_summary'] = out['evidence_summary']
        out = selected
    _json_out(out)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog='sportrun device', description='基于有限设备目录与只读 getHome 的设备字段解析')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p_resolve = sub.add_parser('resolve', help='通过选项树确定并验证设备字段')
    p_resolve.add_argument('--account', required=True, help='账号别名/openid/userid')
    p_resolve.add_argument('--non-interactive', action='store_true', help='不进入选项树，只返回 next_action')
    p_resolve.add_argument('--json', action='store_true', help='输出 JSON')
    p_list = sub.add_parser('list', help='列出账号设备档案')
    p_list.add_argument('--account', required=True)
    p_show = sub.add_parser('show', help='查看账号设备档案详情')
    p_show.add_argument('--account', required=True)
    p_show.add_argument('--profile-id', default='')
    p_use = sub.add_parser('use', help='切换账号内激活的已验证设备档案')
    p_use.add_argument('--account', required=True)
    p_use.add_argument('profile_id')
    p_catalog = sub.add_parser('catalog', help='设备目录信息')
    catalog_sub = p_catalog.add_subparsers(dest='catalog_cmd')
    p_cat_list = catalog_sub.add_parser('list', help='查看目录覆盖与来源')
    p_cat_list.add_argument('--platform', choices=list(device_catalog.PLATFORM_LABELS))
    args = ap.parse_args(argv)
    if args.cmd == 'resolve':
        return cmd_resolve(args)
    if args.cmd == 'list':
        return cmd_list(args)
    if args.cmd == 'show':
        return cmd_show(args)
    if args.cmd == 'use':
        return cmd_use(args)
    if args.cmd == 'catalog':
        if getattr(args, 'catalog_cmd', None) == 'list':
            return cmd_catalog_list(args)
        p_catalog.print_help()
        return 0
    return 2


if __name__ == '__main__':
    sys.exit(main())
