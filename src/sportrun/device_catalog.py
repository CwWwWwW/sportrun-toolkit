#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Versioned device catalog and candidate generation.

All user-facing device selections come from the bundled catalog. No raw brand,
model or UA strings are accepted from the CLI option tree.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


CATALOG_DIR = Path(__file__).resolve().with_name('device_catalog')

PLATFORM_FILES = {
    'ios': 'ios_models.json',
    'android': 'android_models.json',
    'ohos': 'ohos_models.json',
    'diagnostic': 'pc_wmpf.json',
}

PLATFORM_LABELS = {
    'ios': 'iPhone / iPad',
    'android': 'Android 手机 / Android 兼容微信环境',
    'ohos': 'HarmonyOS / OpenHarmony（仅已验证原生字段）',
    'diagnostic': 'PC WMPF / DevTools（仅诊断）',
}


class CatalogError(ValueError):
    """设备目录缺失或结构非法。"""


@dataclass(frozen=True)
class CatalogEntry:
    option_id: str
    platform_family: str
    brand: str
    native_brand: str
    brand_candidates: tuple[str, ...]
    native_model: str
    marketing_name: str
    series: str
    region_label: str
    region_tags: tuple[str, ...]
    variant_label: str
    hardware_id: str = ''
    mapped_from_unknown: bool = False
    mapped_model: str = ''
    os_family: str = ''
    os_candidates: tuple[str, ...] = ()
    os_version_status: str = 'unknown'
    ua_template_id: str = ''
    source_files: tuple[str, ...] = ()
    source_names: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    device_codenames: tuple[str, ...] = ()
    confidence: str = 'unknown'
    resolution_eligible: bool = False
    diagnostic_only: bool = False
    native_fields_verified: bool = True
    variants: tuple[dict, ...] = ()
    native_system: str = ''

    def option_path(self, platform: str) -> tuple[str, ...]:
        parts = [PLATFORM_LABELS.get(platform, platform), self.brand]
        if self.series:
            parts.append(self.series)
        parts.append(self.marketing_name)
        if self.variant_label and self.variant_label != self.marketing_name:
            parts.append(self.variant_label)
        return tuple(parts)


@dataclass(frozen=True)
class DeviceCandidate:
    brand: str
    model: str
    user_agent: str
    platform_family: str
    catalog_entry_id: str
    option_path: tuple[str, ...]
    marketing_name: str
    hardware_id: str
    region: str
    source: str
    confidence: str
    diagnostic_only: bool = False
    diagnostic_system: str = ''
    os_family: str = ''
    os_candidates: tuple[str, ...] = ()


def diagnostic_system_for(platform: str, system: str) -> str:
    """Apply the reverse-engineered HarmonyOS diagnostic rewrite only.

    This value is stored for diagnostics and is never part of a SportRun
    request. Other platforms keep their source string unchanged.
    """
    value = str(system or '')
    if platform == 'ohos' and 'OpenHarmonyOS' not in value:
        # JavaScript String.prototype.replace with a string argument rewrites
        # only the first occurrence; mirror that detail exactly.
        value = value.replace('HarmonyOS', 'OpenHarmonyOS', 1)
    return value


def _as_tuple(value):
    if value is None:
        return ()
    if isinstance(value, (list, tuple)):
        return tuple(value)
    return (value,)


def _entry_from_dict(raw: dict, platform: str) -> CatalogEntry:
    required = ('option_id', 'platform_family', 'brand', 'native_brand', 'native_model', 'marketing_name')
    missing = [k for k in required if not str(raw.get(k) or '').strip()]
    if missing:
        raise CatalogError('设备目录条目缺少字段 %s: %s' % (', '.join(missing), raw.get('option_id') or '<no-id>'))
    family = str(raw.get('platform_family') or platform)
    if family == 'ohos' and not raw.get('native_fields_verified', False):
        eligible = False
    else:
        eligible = bool(raw.get('resolution_eligible', False))
    return CatalogEntry(
        option_id=str(raw['option_id']),
        platform_family=family,
        brand=str(raw['brand']),
        native_brand=str(raw['native_brand']),
        brand_candidates=_as_tuple(raw.get('brand_candidates') or [raw['native_brand']]),
        native_model=str(raw['native_model']),
        marketing_name=str(raw['marketing_name']),
        series=str(raw.get('series') or '其他已收录机型'),
        region_label=str(raw.get('region_label') or ''),
        region_tags=_as_tuple(raw.get('region_tags')),
        variant_label=str(raw.get('variant_label') or raw.get('marketing_name') or ''),
        hardware_id=str(raw.get('hardware_id') or ''),
        mapped_from_unknown=bool(raw.get('mapped_from_unknown', False)),
        mapped_model=str(raw.get('mapped_model') or ''),
        os_family=str(raw.get('os_family') or family),
        os_candidates=_as_tuple(raw.get('os_candidates')),
        os_version_status=str(raw.get('os_version_status') or 'unknown'),
        ua_template_id=str(raw.get('ua_template_id') or ''),
        source_files=_as_tuple(raw.get('source_files')),
        source_names=_as_tuple(raw.get('source_names')),
        aliases=_as_tuple(raw.get('aliases')),
        device_codenames=_as_tuple(raw.get('device_codenames')),
        confidence=str(raw.get('confidence') or 'unknown'),
        resolution_eligible=eligible,
        diagnostic_only=bool(raw.get('diagnostic_only', False)),
        native_fields_verified=bool(raw.get('native_fields_verified', True)),
        variants=tuple(raw.get('variants') or ()),
        native_system=str(raw.get('native_system') or raw.get('diagnostic_system') or ''),
    )


class DeviceCatalog:
    def __init__(self, entries: list[CatalogEntry], templates: dict, metadata: dict, deferred_ohos: list[dict],
                 deferred_android_unverified: list[dict] | None = None):
        self.entries = entries
        self.templates = templates
        self.metadata = metadata
        self.deferred_ohos = deferred_ohos
        self.deferred_android_unverified = list(deferred_android_unverified or [])
        self.by_id = {e.option_id: e for e in entries}
        if len(self.by_id) != len(entries):
            raise CatalogError('设备目录存在重复 option_id')
        self._by_platform = defaultdict(list)
        self._by_brand = defaultdict(list)
        for entry in entries:
            if entry.resolution_eligible:
                self._by_platform[entry.platform_family].append(entry)
                self._by_brand[(entry.platform_family, entry.brand)].append(entry)

    def entries_for(self, platform: str) -> list[CatalogEntry]:
        return list(self._by_platform.get(platform, []))

    def entry(self, option_id: str) -> CatalogEntry:
        try:
            return self.by_id[option_id]
        except KeyError:
            raise CatalogError('设备目录条目不存在: %s' % option_id)

    def brands(self, platform: str) -> list[str]:
        counts = Counter(e.brand for e in self.entries_for(platform))
        return sorted(counts, key=lambda b: (-counts[b], b.lower()))

    def series(self, platform: str, brand: str) -> list[str]:
        vals = {e.series or '其他已收录机型' for e in self._by_brand.get((platform, brand), ())}
        return sorted(vals, key=lambda s: (s == 'Google Play 已认证设备', s == '其他已收录机型', s.lower()))

    def models(self, platform: str, brand: str, series: str | None = None) -> list[str]:
        vals = {
            e.marketing_name for e in self._by_brand.get((platform, brand), ())
            if (series is None or (e.series or '其他已收录机型') == series)
        }
        return sorted(vals, key=str.lower)

    def variants(self, platform: str, brand: str, marketing_name: str, series: str | None = None) -> list[CatalogEntry]:
        rows = [
            e for e in self._by_brand.get((platform, brand), ())
            if e.marketing_name == marketing_name
            and (series is None or (e.series or '其他已收录机型') == series)
        ]
        # Prefer source-backed region variants before anonymous Play aliases.
        rows.sort(key=lambda e: (
            'mobilemodels:' not in '|'.join(e.source_files),
            e.region_label.lower(), e.option_id,
        ))
        return rows

    def platform_counts(self) -> dict[str, int]:
        return {p: len(self.entries_for(p)) for p in PLATFORM_LABELS}

    def render_ua(self, entry: CatalogEntry, model: str | None = None) -> str:
        template = (self.templates.get('templates') or {}).get(entry.ua_template_id)
        if not template:
            raise CatalogError('设备目录条目缺少 UA 模板: %s' % entry.ua_template_id)
        defaults = self.templates.get('defaults') or {}
        values = {
            'model': model or entry.native_model,
            'android_version': defaults.get('android_version', '16'),
            'build_id': defaults.get('build_id', 'unknown'),
        }
        try:
            return template.format(**values)
        except KeyError as exc:
            raise CatalogError('UA 模板占位符缺失: %s' % exc)

    def candidates_for_entry(self, entry: CatalogEntry, platform: str | None = None) -> list[DeviceCandidate]:
        platform = platform or entry.platform_family
        models = []
        if platform == 'ios':
            marketing = entry.marketing_name
            hardware = entry.hardware_id
            if entry.mapped_from_unknown:
                models = [entry.mapped_model or marketing, marketing + '<' + hardware + '>', hardware, 'unknown<' + hardware + '>']
            else:
                models = [marketing + '<' + hardware + '>', marketing, hardware, 'unknown<' + hardware + '>']
        else:
            models = [entry.native_model]
        seen = set()
        out = []
        path = entry.option_path(platform)
        brands = (entry.native_brand,) if platform == 'ios' else (entry.brand_candidates or (entry.native_brand,))
        for brand in brands[:4]:
            for model in models:
                key = (brand, model)
                if not brand or not model or key in seen:
                    continue
                seen.add(key)
                out.append(DeviceCandidate(
                    brand=brand,
                    model=model,
                    user_agent=self.render_ua(entry, model),
                    platform_family=entry.platform_family,
                    catalog_entry_id=entry.option_id,
                    option_path=path,
                    marketing_name=entry.marketing_name,
                    hardware_id=entry.hardware_id,
                    region=entry.region_label,
                    source='catalog:' + ','.join(entry.source_names),
                    confidence=entry.confidence,
                    diagnostic_only=entry.diagnostic_only,
                    diagnostic_system=diagnostic_system_for(platform, entry.native_system),
                    os_family=entry.os_family,
                    os_candidates=entry.os_candidates,
                ))
        return out

    def candidates_for_entries(self, entries: list[CatalogEntry], platform: str | None = None) -> list[DeviceCandidate]:
        out, seen = [], set()
        for entry in entries:
            for candidate in self.candidates_for_entry(entry, platform):
                key = (candidate.brand, candidate.model)
                if key not in seen:
                    seen.add(key)
                    out.append(candidate)
        return out


def _load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise CatalogError('设备目录文件缺失: %s' % path)
    except Exception as exc:
        raise CatalogError('设备目录 JSON 非法: %s (%s)' % (path, exc))


@lru_cache(maxsize=1)
def load_catalog() -> DeviceCatalog:
    if not CATALOG_DIR.is_dir():
        raise CatalogError('设备目录不存在: %s' % CATALOG_DIR)
    templates = _load_json(CATALOG_DIR / 'ua_templates.json')
    metadata = _load_json(CATALOG_DIR / 'catalog_metadata.json')
    raw_entries = []
    deferred = []
    deferred_android_unverified = []
    for platform, filename in (('ios', 'ios_models.json'), ('android', 'android_models.json'), ('diagnostic', 'pc_wmpf.json')):
        doc = _load_json(CATALOG_DIR / filename)
        if platform == 'android':
            deferred_android_unverified = list(doc.get('deferred_entries') or [])
        for raw in doc.get('entries') or []:
            family = str(raw.get('platform_family') or platform)
            if platform == 'android' and family not in ('android', 'android_or_ohos'):
                continue
            raw_entries.append(_entry_from_dict(raw, family))
    ohos_doc = _load_json(CATALOG_DIR / 'ohos_models.json')
    deferred = list(ohos_doc.get('deferred_entries') or [])
    for raw in ohos_doc.get('entries') or []:
        raw_entries.append(_entry_from_dict(raw, 'ohos'))
    return DeviceCatalog(raw_entries, templates, metadata, deferred, deferred_android_unverified)


def platform_options() -> list[dict]:
    catalog = load_catalog()
    counts = catalog.platform_counts()
    return [
        {'id': platform, 'label': PLATFORM_LABELS[platform], 'count': counts.get(platform, 0)}
        for platform in PLATFORM_LABELS
    ]


def selection_options(platform: str, brand: str = '', series: str = '', marketing_name: str = '') -> list[dict]:
    """Return the next finite option list for the guided resolver."""
    catalog = load_catalog()
    if not brand:
        return [{'id': b, 'label': b} for b in catalog.brands(platform)]
    if not series:
        return [{'id': s, 'label': s} for s in catalog.series(platform, brand)]
    if not marketing_name:
        return [{'id': m, 'label': m} for m in catalog.models(platform, brand, series)]
    rows = catalog.variants(platform, brand, marketing_name, series)
    return variant_options(rows)


def variant_options(rows: list[CatalogEntry]) -> list[dict]:
    """Render unambiguous finite option labels for one sibling group."""
    out = []
    for row in rows:
        label = row.variant_label or row.region_label or row.option_id
        if row.region_label and row.region_label not in label and len(rows) > 1:
            label += ' — ' + row.region_label
        if len(rows) > 1:
            label += ' · MODEL=' + row.native_model
        if len(row.brand_candidates) > 1:
            label += ' [BRAND候选: ' + ' / '.join(row.brand_candidates) + ']'
        if row.confidence == 'brand_candidate_set':
            label += ' [来源字段候选，待只读验证]'
        if row.os_family == 'android_or_ohos':
            label += ' [仅 Android 兼容路径；原生系统字段未核验]'
        elif row.os_candidates and len(row.os_candidates) > 1:
            label += ' [' + '/'.join(row.os_candidates) + ']'
        out.append({'id': row.option_id, 'label': label, 'entry': row})
    duplicate_labels = {label for label, count in Counter(item['label'] for item in out).items() if count > 1}
    for item in out:
        if item['label'] in duplicate_labels:
            item['label'] += ' · 选项ID=' + item['id']
    return out


def entries_for_selection(platform: str, option_ids: list[str] | None = None) -> list[CatalogEntry]:
    catalog = load_catalog()
    if option_ids:
        return [catalog.entry(option_id) for option_id in option_ids]
    return catalog.entries_for(platform)


def reset_cache():
    load_catalog.cache_clear()
