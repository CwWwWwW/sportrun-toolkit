import importlib.util
from pathlib import Path

from sportrun import device_catalog


def test_catalog_coverage_and_sources():
    catalog = device_catalog.load_catalog()
    counts = catalog.platform_counts()
    assert counts['ios'] >= 150
    assert counts['android'] >= 44000
    assert counts['ohos'] == 0  # 未验证 HarmonyOS 原生 bridge 字段不得进入选项树
    assert counts['diagnostic'] == 2
    assert catalog.metadata['counts']['android_or_ohos'] >= 1000
    assert len(catalog.brands('android')) >= 3000
    assert len(catalog.deferred_ohos) >= 1000
    assert len(catalog.deferred_android_unverified) >= 40
    assert all(not e.get('resolution_eligible') for e in catalog.deferred_ohos)
    assert all(not e.get('native_fields_verified') for e in catalog.deferred_ohos)
    assert catalog.metadata['ios_unknown_map_count'] == 28
    names = {s.get('name') for s in catalog.metadata.get('sources') or []}
    assert {'MobileModels', 'Google Play Supported Devices'} <= names


def test_iphone_candidate_order_matches_reverse_rules():
    catalog = device_catalog.load_catalog()
    by_hw = {e.hardware_id: e for e in catalog.entries if e.hardware_id}
    air = catalog.candidates_for_entry(by_hw['iPhone18,4'], 'ios')
    assert [c.model for c in air] == [
        'iPhone Air<iPhone18,4>', 'iPhone Air', 'iPhone18,4', 'unknown<iPhone18,4>'
    ]
    ip13 = catalog.candidates_for_entry(by_hw['iPhone14,5'], 'ios')
    assert [c.model for c in ip13] == [
        'iPhone 13', 'iPhone 13<iPhone14,5>', 'iPhone14,5', 'unknown<iPhone14,5>'
    ]
    assert all(c.brand == 'iPhone' for c in air + ip13)


def test_android_xiaomi17_regions_have_exact_build_models_without_unknown_mapping():
    catalog = device_catalog.load_catalog()
    rows = [e for e in catalog.entries if e.brand == 'Xiaomi' and e.native_model in ('25113PN0EC', '25113PN0EG', '25113PN0EI')]
    assert {e.native_model for e in rows} == {'25113PN0EC', '25113PN0EG', '25113PN0EI'}
    for entry in rows:
        assert entry.platform_family == 'android'
        assert entry.os_candidates == ('android',)
        candidates = catalog.candidates_for_entry(entry, 'android')
        assert [c.model for c in candidates] == [entry.native_model]
        assert 'MiniProgramEnv/android' in candidates[0].user_agent
        assert entry.native_model in candidates[0].user_agent


def test_huawei_honor_are_multi_os_and_ohos_catalog_is_deferred_only():
    catalog = device_catalog.load_catalog()
    rows = [e for e in catalog.entries_for('android') if e.os_family == 'android_or_ohos']
    assert rows
    assert {e.brand for e in rows} <= {'HUAWEI', 'HONOR'}
    assert all(e.os_candidates == ('android', 'ohos') for e in rows)
    assert all(e.platform_family == 'android' for e in rows)
    assert catalog.entries_for('ohos') == []


def test_xiaomi17_option_tree_returns_only_region_variants():
    catalog = device_catalog.load_catalog()
    entry = next(e for e in catalog.entries if e.native_model == '25113PN0EC')
    options = device_catalog.selection_options(
        'android', brand='Xiaomi', series=entry.series, marketing_name='Xiaomi 17')
    ids = {o['id'] for o in options}
    assert len(ids) >= 3
    models = {catalog.entry(i).native_model for i in ids}
    assert {'25113PN0EC', '25113PN0EG', '25113PN0EI'} <= models


def test_sibling_labels_distinguish_exact_models_and_brand_candidates():
    catalog = device_catalog.load_catalog()
    rows = [e for e in catalog.entries_for('android') if e.marketing_name == 'Galaxy S4']
    assert len(rows) >= 10
    options = device_catalog.variant_options(rows)
    labels = [item['label'] for item in options]
    assert len(labels) == len(set(labels))
    assert all('MODEL=' in label for label in labels)
    assert any('BRAND候选:' in label for label in labels)
    for row in rows:
        assert 1 <= len(row.brand_candidates) <= 4
        candidates = catalog.candidates_for_entry(row, 'android')
        assert 1 <= len(candidates) <= 4
        assert {candidate.brand for candidate in candidates} <= set(row.brand_candidates)


def test_major_android_brand_candidates_include_known_native_casings():
    catalog = device_catalog.load_catalog()
    lge = next(e for e in catalog.entries if e.brand == 'lge' and e.native_brand == 'lge')
    assert {'lge', 'LGE'} <= set(lge.brand_candidates)
    tcl = next(e for e in catalog.entries if e.brand == 'TCL' and 'Alcatel' in e.brand_candidates)
    assert {'TCL', 'Alcatel'} <= set(tcl.brand_candidates)
    tecno = next(e for e in catalog.entries if e.brand.lower() == 'tecno')
    assert {'Tecno', 'TECNO'} <= set(tecno.brand_candidates)


def test_company_label_brand_candidates_prefer_short_runtime_family_token():
    path = Path(__file__).resolve().parents[1] / 'tools' / 'generate_device_catalog.py'
    spec = importlib.util.spec_from_file_location('sportrun_generate_catalog_brands', path)
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    candidates = generator.explicit_brand_candidates('Admiral Overseas Corporation')
    assert len(candidates) <= 4
    assert {'Admiral', 'ADMIRAL'} <= set(candidates)


def test_form_factor_classifier_handles_compact_tokens_with_phone_controls():
    path = Path(__file__).resolve().parents[1] / 'tools' / 'generate_device_catalog.py'
    spec = importlib.util.spec_from_file_location('sportrun_generate_catalog_form_factor', path)
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)

    for values in (
        ('Centerm', 'CTA Q7', 'SmartPOS'),
        ('MicroTouch', 'MACH_POS', 'MACH_POS'),
        ('Moka', 'POS_Device_Moka_Prime', 'POS_Device'),
        ('Mgears', 'Mstick4', 'Mstick4'),
        ('ADVAN', 'ADVAN_TAB_A10S', 'ADVAN_TAB_A10S'),
        ('HONOR', 'HONOR MagicPad2', 'Rolland2'),
    ):
        assert generator.is_non_phone(*values)

    assert not generator.is_non_phone('Coolpad', '8297', 'Coolpad F1')
    assert not generator.is_non_phone('asus', 'PadFone X', 'PadFone X')
    assert not generator.is_non_phone('OPPO', 'PADM00', 'OPPO A3')
    assert not generator.is_non_phone('LGE', 'LG Optimus HUB', 'univa_eur-xx', 'LG-E510')
    assert not generator.is_non_phone('LGE', 'LG Prime II', 'v10', 'LG-X170fTV')
    assert not generator.is_non_phone('Nokia', 'Nokia 5.1 Plus', 'PDA_sprout', 'Nokia 5.1 Plus')
    assert not generator.is_non_phone('Lenovo', 'PB1-770M/Lenovo PHAB Plus', 'PB1-770M', 'EveryPad3')


def test_diagnostic_catalog_is_marked_non_binding():
    catalog = device_catalog.load_catalog()
    rows = catalog.entries_for('diagnostic')
    assert rows and all(e.diagnostic_only for e in rows)
    wmpf = next(e for e in rows if e.native_brand == 'microsoft')
    assert (wmpf.native_brand, wmpf.native_model) == ('microsoft', 'microsoft')


def test_ohos_system_rewrite_is_diagnostic_only():
    assert device_catalog.diagnostic_system_for('ohos', 'HarmonyOS 5.1') == 'OpenHarmonyOS 5.1'
    assert device_catalog.diagnostic_system_for(
        'ohos', 'HarmonyOS Gateway / HarmonyOS Mobile'
    ) == 'OpenHarmonyOS Gateway / HarmonyOS Mobile'
    assert device_catalog.diagnostic_system_for('ohos', 'OpenHarmonyOS 5.1') == 'OpenHarmonyOS 5.1'
    assert device_catalog.diagnostic_system_for('ohos', 'Linux 6.6') == 'Linux 6.6'
    assert device_catalog.diagnostic_system_for('android', 'HarmonyOS 4.2') == 'HarmonyOS 4.2'


def test_independent_catalog_audit_passes():
    path = Path(__file__).resolve().parents[1] / 'tools' / 'audit_device_catalog.py'
    spec = importlib.util.spec_from_file_location('sportrun_catalog_audit_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.run_audit()
    assert result['ok'], result['failures']
    assert result['check_count'] >= 20
