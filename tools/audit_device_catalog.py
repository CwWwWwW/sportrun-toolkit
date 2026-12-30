#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent structural and coverage audit for the generated device catalog."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from sportrun import device_catalog  # noqa: E402


# Deliberately independent from generate_device_catalog.phone_skip_re. This is
# the audit golden rule set; changing the generator cannot silently change it.
INDEPENDENT_NON_PHONE_RE = re.compile(
    r'Mi\s*TV|ACTAB|ATAB|Kids[\s_-]?Tab|Nova[\s_-]?Tab|Clem\s*Pad|Clear\s*Pad|MPAD|'
    r'SmartPOS|SoftPOS|MACH[\s_-]?POS|POS[\s_-]?Device|NebuPOS|POS[\s_-]?\d|'
    r'Portable\s*TV|(?:Android|Google|Smart)\s*TV|TV\s*Box|[A-Za-z]+Stick|'
    r'\bDisplay\b|\bWear\b|\bKiosk\b|\bScanner\b|\bTerminal\b|\bPOSTerminal\b|'
    r'SUNMI|\bPAX\b|Verifone|Ingenico|\bPDA\b|\bEDA[\s_-]?\d|'
    r'\bTablet\b|\bTab\b|[A-Za-z]{2,}(?:Tab|Pad)\b|(?:Android|Google|Smart)\s*TV|\bTV\b|Smart[\s-]*Watch|'
    r'Wear\s*OS|Chromebook|Notebook|Laptop|Accessory|Projector|Router|Camera|Speaker|'
    r'Automotive|Car\s+Head|Game\s+Console|Drone|Robot', re.I,
)
KNOWN_NON_PHONE_MODELS = {
    'MiTV-AXFR0', 'ACTAB1022', 'KidsTAB7_EEA', 'CLEMPAD10_2023', 'NEBUPOS3',
    'CTA Q7', 'MACH_POS', 'POS_Device_Moka_Prime', 'Lark1SoftPOS', 'Mstick4',
}
KNOWN_PHONE_MODELS = {
    '25113PN0EC', '25113PN0EG', '25113PN0EI', 'SM-S921B', 'Pixel 8',
    '23013RK75C', 'PadFone', 'PADM00', '8297', 'LG-E510', 'LG-X170fTV', 'Lenovo PB1-770M',
    'Nokia 5.1 Plus',
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_lf(path: Path) -> str:
    """Hash text content with LF endings so Windows CRLF checkouts match CI."""
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def _load_generator():
    path = ROOT / 'tools' / 'generate_device_catalog.py'
    spec = importlib.util.spec_from_file_location('sportrun_generate_device_catalog', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Audit:
    def __init__(self):
        self.checks = []
        self.failures = []

    def check(self, name: str, ok: bool, detail: str = ''):
        self.checks.append({'name': name, 'ok': bool(ok), 'detail': detail})
        if not ok:
            self.failures.append('%s: %s' % (name, detail))


def run_audit(mobilemodels_dir: str = '', google_csv: str = '') -> dict:
    audit = Audit()
    device_catalog.reset_cache()
    catalog = device_catalog.load_catalog()
    entries = list(catalog.entries)
    meta = catalog.metadata
    counts = meta.get('counts') or {}

    audit.check('catalog_nonempty', len(entries) >= 44000, 'entries=%d' % len(entries))
    audit.check('android_coverage', counts.get('android_total', 0) >= 44000,
                'android_total=%s' % counts.get('android_total'))
    audit.check('ios_coverage', counts.get('ios', 0) >= 150, 'ios=%s' % counts.get('ios'))
    audit.check('diagnostic_entries', counts.get('diagnostic', 0) == 2,
                'diagnostic=%s' % counts.get('diagnostic'))
    audit.check('unknown_map_28', len(meta.get('ios_unknown_map') or {}) == 28,
                'count=%d' % len(meta.get('ios_unknown_map') or {}))
    audit.check('ohos_verified_only', counts.get('ohos_eligible', 0) == 0,
                'unverified HarmonyOS native bridge entries must not be eligible')
    audit.check('ohos_deferred_present', counts.get('ohos_deferred', 0) > 0,
                'deferred=%s' % counts.get('ohos_deferred'))
    unverified_brand = list(catalog.deferred_android_unverified)
    audit.check(
        'unverified_android_brand_present',
        len(unverified_brand) == (
            counts.get('android_deferred_unverified_brand', 0)
            + counts.get('android_deferred_brand_candidates_exceed_4', 0)
        ),
        'loaded=%d recorded=%s+%s' % (
            len(unverified_brand), counts.get('android_deferred_unverified_brand'),
            counts.get('android_deferred_brand_candidates_exceed_4'),
        ),
    )
    audit.check(
        'unverified_android_brand_isolated',
        bool(unverified_brand) and all(
            not row.get('resolution_eligible') and not row.get('native_fields_verified') and (
                (row.get('deferred_reason') == 'missing_exact_build_brand' and not row.get('native_brand'))
                or (row.get('deferred_reason') == 'brand_candidates_exceed_4'
                    and len(row.get('brand_candidates') or []) > 4)
            ) for row in unverified_brand
        ),
        'entries without a verified Build.BRAND must not enter the resolver',
    )
    overflow = [
        row for row in unverified_brand
        if row.get('deferred_reason') == 'brand_candidates_exceed_4'
    ]
    audit.check(
        'brand_candidate_overflow_not_truncated',
        len(overflow) == counts.get('android_deferred_brand_candidates_exceed_4', 0)
        and all(not row.get('resolution_eligible') and len(row.get('brand_candidates') or []) > 4 for row in overflow),
        'candidate sets over four must be deferred with all hypotheses preserved',
    )

    ids = Counter(e.option_id for e in entries)
    dup_ids = [k for k, v in ids.items() if v > 1]
    audit.check('unique_option_ids', not dup_ids, 'duplicates=%s' % dup_ids[:5])

    missing = []
    bad_os = []
    bad_ua = []
    bad_platform = []
    for e in entries:
        if not (e.option_id and e.brand and e.native_brand and e.native_model and e.marketing_name and e.series):
            missing.append(e.option_id)
        if e.platform_family == 'ios':
            if e.brand != 'iPhone' or e.native_brand != 'iPhone' or e.os_family != 'ios' or e.os_candidates != ('ios',):
                bad_os.append(e.option_id)
        elif e.platform_family == 'android':
            if e.os_family == 'android':
                if e.os_candidates != ('android',):
                    bad_os.append(e.option_id)
            elif e.os_family == 'android_or_ohos':
                if e.brand not in ('HUAWEI', 'HONOR') or e.os_candidates != ('android', 'ohos'):
                    bad_os.append(e.option_id)
            else:
                bad_os.append(e.option_id)
        elif e.platform_family == 'ohos':
            if not e.native_fields_verified or not e.resolution_eligible:
                bad_platform.append(e.option_id)
        elif e.platform_family == 'diagnostic':
            if not e.diagnostic_only:
                bad_platform.append(e.option_id)
        else:
            bad_platform.append(e.option_id)
        if e.ua_template_id not in (catalog.templates.get('templates') or {}):
            bad_ua.append(e.option_id)
    audit.check('required_fields', not missing, 'missing=%s' % missing[:10])
    audit.check('os_classification_matrix', not bad_os, 'bad=%s' % bad_os[:10])
    audit.check('platform_rules', not bad_platform, 'bad=%s' % bad_platform[:10])
    audit.check('ua_templates_complete', not bad_ua, 'bad=%s' % bad_ua[:10])

    gen = _load_generator()
    non_phone = [
        e.option_id for e in entries
        if e.platform_family == 'android'
        and gen.is_non_phone(e.brand, e.native_model, e.marketing_name, e.series, e.variant_label)
    ]
    audit.check('android_non_phone_exclusions', not non_phone, 'leaked=%s' % non_phone[:10])
    independent_non_phone = []
    for e in entries:
        if e.platform_family != 'android':
            continue
        fields = [e.brand, e.native_model, e.marketing_name, e.series, e.variant_label]
        if e.brand.lower() == 'coolpad':
            fields = [re.sub(r'(?i)coolpad', ' ', value) for value in fields]
        combined = ' '.join(fields)
        if INDEPENDENT_NON_PHONE_RE.search(combined) or e.native_model in KNOWN_NON_PHONE_MODELS:
            independent_non_phone.append(e.option_id)
    audit.check(
        'independent_non_phone_audit', not independent_non_phone,
        'independent golden leak=%s' % independent_non_phone[:10],
    )
    android_models = {e.native_model for e in entries if e.platform_family == 'android'}
    missing_phone_controls = sorted(KNOWN_PHONE_MODELS - android_models)
    audit.check(
        'phone_filter_false_positive_controls', not missing_phone_controls,
        'known phones removed=%s' % missing_phone_controls,
    )

    sibling_groups = defaultdict(list)
    for e in entries:
        if e.platform_family in ('android', 'ios'):
            sibling_groups[(e.platform_family, e.brand, e.series, e.marketing_name)].append(e)
    duplicate_label_groups = []
    ambiguous_leaf_examples = []
    for key, rows in sibling_groups.items():
        options = device_catalog.variant_options(rows)
        labels = [item['label'] for item in options]
        if len(labels) != len(set(labels)):
            duplicate_label_groups.append(key)
        positive = {item['entry'].native_model for item in options if 'Galaxy S4' in key[3]}
        if positive:
            ambiguous_leaf_examples.append({
                'key': list(key), 'labels': labels[:5], 'models': sorted(positive)[:5],
            })
    audit.check(
        'leaf_option_labels_unique', not duplicate_label_groups,
        'duplicate groups=%s' % duplicate_label_groups[:5],
    )
    galaxy_s4 = next((x for x in ambiguous_leaf_examples if x['key'][1] == 'samsung'), None)
    audit.check(
        'duplicate_label_regression_has_model', bool(galaxy_s4) and any(
            'MODEL=' in label for label in galaxy_s4['labels']
        ),
        'Galaxy S4 sibling labels must expose Build.MODEL',
    )

    bad_brand_candidates = [
        e.option_id for e in entries
        if e.platform_family == 'android' and (
            not (1 <= len(e.brand_candidates) <= 4)
            or len(set(e.brand_candidates)) != len(e.brand_candidates)
            or e.native_brand not in e.brand_candidates
        )
    ]
    audit.check(
        'android_bounded_brand_candidates', not bad_brand_candidates,
        'entries outside 1..4=%s' % bad_brand_candidates[:10],
    )
    lge_rows = [e for e in entries if e.platform_family == 'android' and e.brand == 'lge']
    tcl_rows = [e for e in entries if e.platform_family == 'android' and e.brand == 'TCL']
    tecno_rows = [e for e in entries if e.platform_family == 'android' and e.brand == 'Tecno']
    audit.check(
        'major_brand_candidate_controls',
        bool(lge_rows) and all({'lge', 'LGE'} <= set(e.brand_candidates) for e in lge_rows)
        and bool(tcl_rows) and all({'TCL', 'Alcatel'} <= set(e.brand_candidates) for e in tcl_rows)
        and bool(tecno_rows) and all({'Tecno', 'TECNO'} <= set(e.brand_candidates) for e in tecno_rows),
        'LGE/TCL/Tecno case and sub-brand candidates must stay finite and explicit',
    )
    falsely_captured_brands = [
        e.option_id for e in entries
        if e.platform_family == 'android' and e.native_fields_verified
    ]
    audit.check(
        'runtime_brand_capture_not_overclaimed', not falsely_captured_brands,
        'source data is not a runtime Build.BRAND capture; bad=%s' % falsely_captured_brands[:10],
    )
    google_region_claims = [
        e.option_id for e in entries
        if e.platform_family == 'android'
        and 'Google Play Supported Devices' in e.source_names
        and 'MobileModels' not in e.source_names
        and (e.region_tags or e.region_label != '地区未在来源中区分')
    ]
    audit.check(
        'google_regions_not_invented', not google_region_claims,
        'Google Play CSV does not carry sales-region facts; bad=%s' % google_region_claims[:10],
    )

    override_path = ROOT / 'data' / 'device_catalog' / 'form_factor_overrides.json'
    override_doc = json.loads(override_path.read_text(encoding='utf-8'))
    override_brand_keys = {str(row.get('brand') or '').lower() for row in override_doc.get('brand_exclusions') or []}
    override_model_keys = {
        (str(row.get('brand') or '').lower(), str(row.get('model') or ''))
        for row in override_doc.get('model_exclusions') or []
    }
    override_leaks = [
        e.option_id for e in entries
        if e.platform_family == 'android' and (
            e.brand.lower() in override_brand_keys or (e.brand.lower(), e.native_model) in override_model_keys
        )
    ]
    audit.check(
        'independent_curated_form_factor_exclusions',
        not override_leaks
        and {'alldocube', 'teclast', 'chuwi', 'bmax', 'cisco', 'smart technologies'} <= override_brand_keys
        and {('atria convergence technologies', 'B860H'), ('cogeco', 'EPICO 4K')} <= override_model_keys,
        'override leaks=%s' % override_leaks[:10],
    )
    override_meta = meta.get('form_factor_overrides') or {}
    audit.check(
        'form_factor_override_hash_match',
        override_meta.get('sha256') == _sha256_lf(override_path),
        'recorded=%s actual=%s' % (override_meta.get('sha256'), _sha256_lf(override_path)),
    )
    override_models = {e.native_model for e in entries if e.platform_family == 'android'}
    override_phone_controls = {
        str(row.get('model') or '') for row in override_doc.get('phone_controls') or []
    }
    audit.check(
        'curated_form_factor_false_positive_controls',
        override_phone_controls <= override_models,
        'known phone controls removed=%s' % sorted(override_phone_controls - override_models),
    )

    # Candidate-rule fixtures.
    by_hw = {e.hardware_id: e for e in entries if e.hardware_id}
    iphone_air = by_hw.get('iPhone18,4')
    iphone_13 = by_hw.get('iPhone14,5')
    audit.check('iphone_air_identifier', bool(iphone_air), 'missing iPhone18,4')
    audit.check('iphone_13_identifier', bool(iphone_13), 'missing iPhone14,5')
    if iphone_air:
        got = [c.model for c in catalog.candidates_for_entry(iphone_air, 'ios')]
        exp = ['iPhone Air<iPhone18,4>', 'iPhone Air', 'iPhone18,4', 'unknown<iPhone18,4>']
        audit.check('iphone_air_candidate_order', got == exp, 'got=%r' % got)
    if iphone_13:
        got = [c.model for c in catalog.candidates_for_entry(iphone_13, 'ios')]
        exp = ['iPhone 13', 'iPhone 13<iPhone14,5>', 'iPhone14,5', 'unknown<iPhone14,5>']
        audit.check('iphone_13_candidate_order', got == exp, 'got=%r' % got)

    xiaomi = {(e.brand, e.native_model): e for e in entries if e.native_model in ('25113PN0EC', '25113PN0EG', '25113PN0EI')}
    audit.check('xiaomi17_cn', ('Xiaomi', '25113PN0EC') in xiaomi, 'missing 25113PN0EC')
    audit.check('xiaomi17_global', ('Xiaomi', '25113PN0EG') in xiaomi, 'missing 25113PN0EG')
    audit.check('xiaomi17_india', ('Xiaomi', '25113PN0EI') in xiaomi, 'missing 25113PN0EI')
    for key in (('Xiaomi', '25113PN0EC'), ('Xiaomi', '25113PN0EG'), ('Xiaomi', '25113PN0EI')):
        if key in xiaomi:
            cands = catalog.candidates_for_entry(xiaomi[key], 'android')
            audit.check('android_no_unknown_map_' + key[1], len(cands) == 1 and cands[0].model == key[1],
                        'candidates=%r' % [c.model for c in cands])

    # Source provenance and optional source hash verification.
    sources = {s.get('name'): s for s in meta.get('sources') or []}
    audit.check('source_mobilemodels', 'MobileModels' in sources and bool(sources['MobileModels'].get('commit')),
                'missing commit')
    audit.check('source_google_play', 'Google Play Supported Devices' in sources and bool(sources['Google Play Supported Devices'].get('sha256')),
                'missing sha256')
    source_details = {}
    if google_csv:
        p = Path(google_csv)
        actual = _sha256(p) if p.is_file() else ''
        expected = (sources.get('Google Play Supported Devices') or {}).get('sha256', '')
        audit.check('google_source_hash_match', actual == expected and bool(actual),
                    'actual=%s expected=%s' % (actual, expected))
        source_details['google_sha256'] = actual
    if mobilemodels_dir:
        mm = Path(mobilemodels_dir)
        meta_mm = sources.get('MobileModels') or {}
        commit = ''
        try:
            commit = subprocess.check_output(['git', '-C', str(mm), 'rev-parse', 'HEAD'], text=True, stderr=subprocess.DEVNULL).strip()
        except Exception:
            pass
        audit.check('mobilemodels_commit_match', bool(commit) and commit == meta_mm.get('commit'),
                    'actual=%s expected=%s' % (commit, meta_mm.get('commit')))
        hash_bad = []
        recorded = {f['name']: f['sha256'] for f in meta_mm.get('files') or []}
        for name, expected in recorded.items():
            p = mm / 'brands' / name
            if not p.is_file() or _sha256(p) != expected:
                hash_bad.append(name)
        audit.check('mobilemodels_file_hashes_match', not hash_bad, 'mismatch=%s' % hash_bad[:8])
        source_details['mobilemodels_commit'] = commit

        policy = meta.get('coverage_policy') or {}
        categorized = set(policy.get('mobilemodels_phone_files') or [])
        categorized.update(policy.get('mobilemodels_ios_files') or [])
        categorized.update(policy.get('mobilemodels_deferred_unverified_brand_files') or [])
        categorized.update(policy.get('mobilemodels_excluded_non_phone_files') or [])
        categorized.update(policy.get('mobilemodels_duplicate_subset_or_language_files') or [])
        all_brand_files = {p.name for p in (mm / 'brands').glob('*.md')}
        audit.check(
            'mobilemodels_files_accounted_for', categorized == all_brand_files,
            'missing_policy=%s unknown_policy=%s' % (
                sorted(all_brand_files - categorized)[:10], sorted(categorized - all_brand_files)[:10]
            ),
        )

        # Reparse without writing to verify counts are reproducible from the snapshot.
        ios = gen.build_ios_catalog(mm / 'brands')
        mobile = []
        for filename, default_brand in gen.PHONE_FILES.items():
            p = mm / 'brands' / filename
            if p.exists():
                mobile.extend(gen.parse_model_groups(p, filename, default_brand))
        mobile = gen.dedupe_entries(mobile)
        google, _stats = gen.load_google_csv(Path(google_csv)) if google_csv else ([], {})
        if google_csv:
            mobile, remaining = gen.merge_google_into_mobile(mobile, google)
            mobile = gen.dedupe_entries(mobile + remaining)
        mobile, _override_reparse_stats = gen.apply_form_factor_overrides(mobile, override_doc)
        mobile = [e for e in mobile if 1 <= len(e.get('brand_candidates') or []) <= 4]
        audit.check('generated_ios_count_reproducible', len(ios) == counts.get('ios'),
                    'reparsed=%d recorded=%s' % (len(ios), counts.get('ios')))
        audit.check('generated_android_count_reproducible', len(mobile) == counts.get('android_total'),
                    'reparsed=%d recorded=%s' % (len(mobile), counts.get('android_total')))
        source_details['reparsed_ios'] = len(ios)
        source_details['reparsed_android_total'] = len(mobile)

    # Coverage samples for independent manual review.
    brands = Counter(e.brand for e in entries if e.platform_family == 'android')
    regions = Counter(tag for e in entries for tag in (e.region_tags or ()))
    result = {
        'ok': not audit.failures,
        'check_count': len(audit.checks),
        'failures': audit.failures,
        'checks': audit.checks,
        'coverage': {
            'total_entries': len(entries),
            'platform_counts': catalog.platform_counts(),
            'android_deferred_missing_exact_brand': sum(
                1 for row in catalog.deferred_android_unverified
                if row.get('deferred_reason') == 'missing_exact_build_brand'
            ),
            'android_deferred_brand_candidates_exceed_4': sum(
                1 for row in catalog.deferred_android_unverified
                if row.get('deferred_reason') == 'brand_candidates_exceed_4'
            ),
            'brand_count': len(brands),
            'top_brands': brands.most_common(30),
            'region_tag_counts': dict(regions.most_common()),
            'metadata_counts': counts,
            'form_factor_overrides': override_meta,
            'evidence_levels': {
                'android_runtime_brand_captured': 0,
                'android_single_brand_candidate_entries': sum(
                    1 for e in entries if e.platform_family == 'android' and len(e.brand_candidates) == 1
                ),
                'android_multi_brand_candidate_entries': sum(
                    1 for e in entries if e.platform_family == 'android' and len(e.brand_candidates) > 1
                ),
                'android_region_undistinguished_entries': sum(
                    1 for e in entries if e.platform_family == 'android'
                    and e.region_label == '地区未在来源中区分'
                ),
                'android_os_compatibility_ambiguous_entries': sum(
                    1 for e in entries if e.platform_family == 'android' and e.os_family == 'android_or_ohos'
                ),
            },
        },
        'source_details': source_details,
    }
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description='Audit generated device catalog coverage and rules')
    ap.add_argument('--mobilemodels-dir', default='')
    ap.add_argument('--google-csv', default='')
    ap.add_argument('--json-out', default='')
    args = ap.parse_args(argv)
    result = run_audit(args.mobilemodels_dir, args.google_csv)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json_out:
        Path(args.json_out).write_text(text + '\n', encoding='utf-8')
    print(text)
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
