#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the versioned device catalog from public model databases.

Sources:
- KHwang9883/MobileModels (CC BY-NC-SA 4.0)
- Google Play Supported Devices CSV (Google public list)

The generated catalog is intentionally data-only. Runtime request logic feeds it
through ``sportrun.device_catalog``; this script never contains account data.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / 'src' / 'sportrun' / 'device_catalog'
DEFAULT_FORM_FACTOR_OVERRIDES = ROOT / 'data' / 'device_catalog' / 'form_factor_overrides.json'

# Reverse-engineered from WeChat 8.0.81 WAServiceMainContext.js (module 1534).
IOS_UNKNOWN_MAP = {
    'iPhone14,2': 'iPhone 13 Pro',
    'iPhone14,3': 'iPhone 13 Pro Max',
    'iPhone14,4': 'iPhone 13 Mini',
    'iPhone14,5': 'iPhone 13',
    'iPhone15,4': 'iPhone 15',
    'iPhone15,5': 'iPhone 15 Plus',
    'iPhone16,1': 'iPhone 15 Pro',
    'iPhone16,2': 'iPhone 15 Pro Max',
    'iPhone17,1': 'iPhone 16 Pro',
    'iPhone17,2': 'iPhone 16 Pro Max',
    'iPhone17,3': 'iPhone 16',
    'iPhone17,4': 'iPhone 16 Plus',
    'iPad11,6': 'iPad (8th generation) Wi-Fi',
    'iPad11,7': 'iPad (8th generation) Wi-Fi + Cellular',
    'iPad12,1': 'iPad (9th generation) Wi-Fi',
    'iPad12,2': 'iPad (9th generation) Wi-Fi + Cellular',
    'iPad13,1': 'iPad Air (4th generation) Wi-Fi',
    'iPad13,2': 'iPad Air (4th generation) Wi-Fi + Cellular',
    'iPad13,4': 'iPad Pro 11 inch (3rd generation) Wi-Fi',
    'iPad13,5': 'iPad Pro 11 inch (3rd generation) Wi-Fi + Cellular (US)',
    'iPad13,6': 'iPad Pro 11 inch (3rd generation) Wi-Fi + Cellular (Global)',
    'iPad13,7': 'iPad Pro 11 inch (3rd generation) Wi-Fi + Cellular (China)',
    'iPad13,8': 'iPad Pro 12.9 inch (5th generation) Wi-Fi',
    'iPad13,9': 'iPad Pro 12.9 inch (5th generation) Wi-Fi + Cellular (US)',
    'iPad13,10': 'iPad Pro 12.9 inch (5th generation) Wi-Fi + Cellular (Global)',
    'iPad13,11': 'iPad Pro 12.9 inch (5th generation) Wi-Fi + Cellular (China)',
    'iPad14,1': 'iPad mini (6th generation) Wi-Fi',
    'iPad14,2': 'iPad mini (6th generation) Wi-Fi + Cellular',
}

PHONE_FILES = {
    'xiaomi.md': 'Xiaomi',
    'huawei_cn.md': 'HUAWEI',
    'huawei_global_en.md': 'HUAWEI',
    'honor_cn.md': 'HONOR',
    'honor_global_en.md': 'HONOR',
    'oppo_cn.md': 'OPPO',
    'oppo_global_en.md': 'OPPO',
    'vivo_cn.md': 'vivo',
    'vivo_global_en.md': 'vivo',
    'oneplus.md': 'OnePlus',
    'oneplus_en.md': 'OnePlus',
    'realme_cn.md': 'realme',
    'realme_global_en.md': 'realme',
    'samsung_cn.md': 'samsung',
    'samsung_global_en.md': 'samsung',
    'asus_cn.md': 'asus',
    'asus_en.md': 'asus',
    'blackshark.md': 'blackshark',
    'blackshark_en.md': 'blackshark',
    'google.md': 'google',
    'meizu.md': 'Meizu',
    'meizu_en.md': 'Meizu',
    'nubia_cn.md': 'nubia',
    'nubia_global_en.md': 'nubia',
    'zte_cn.md': 'ZTE',
    'motorola_cn.md': 'motorola',
    'lenovo_cn.md': 'Lenovo',
    'nokia_cn.md': 'Nokia',
    'nothing.md': 'Nothing',
    'sony.md': 'Sony',
    'sony_cn.md': 'Sony',
    'smartisan.md': 'smartisan',
    'coolpad.md': 'Coolpad',
    'letv.md': 'Letv',
    '360shouji.md': '360',
}

BRAND_ALIASES = {
    'google': 'google',
    'samsung': 'samsung',
    'xiaomi': 'Xiaomi',
    'redmi': 'Redmi',
    'poco': 'POCO',
    'huawei': 'HUAWEI',
    'honor': 'HONOR',
    'oppo': 'OPPO',
    'vivo': 'vivo',
    'oneplus': 'OnePlus',
    'realme': 'realme',
    'asus': 'asus',
    'sony': 'Sony',
    'meizu': 'Meizu',
    'motorola': 'motorola',
    'zte': 'ZTE',
    'black shark': 'blackshark',
    'blackshark': 'blackshark',
    'nothing': 'Nothing',
    'hmd global': 'HMD Global',
    'nokia': 'Nokia',
    'lge': 'lge',
    'lg': 'lge',
    'tct (alcatel)': 'TCL',
    'alcatel': 'Alcatel',
    'tcl': 'TCL',
}

# Retail/marketing labels are not guaranteed to equal android.os.Build.BRAND.
# These cross-family values remain bounded verification hypotheses; getHome
# must return 000000 before any candidate is persisted as a device profile.
BRAND_CROSS_CANDIDATES = {
    'redmi': ('Xiaomi',),
    'poco': ('Xiaomi',),
    'huawei': ('HONOR',),
    'honor': ('HUAWEI',),
    'tcl': ('Alcatel', 'TCT'),
    'alcatel': ('TCL', 'TCT'),
    'tct': ('TCL', 'Alcatel'),
    'lge': ('LG', 'LGE'),
    'tecno': ('TECNO', 'tecno'),
    'itel': ('ITEL', 'itel'),
    'blu': ('BLU', 'blu'),
}

SECTION_SKIP_RE = re.compile(
    r'平板|Tablet|iPad|MatePad|MediaPad|MateBook|MagicBook|笔记本|电脑|智慧屏|穿戴|手表|手环|儿童手表|'
    r'Watch|Wear|Band|Buds|耳机|音箱|路由器|电视|\bTV\b|显示器|投影|学习机|词典笔|阅读器|车机|'
    r'掌机|游戏机|VR|\bAR\b|Chromebook|Laptop|Notebook|Smart Display|E-?Reader', re.I,
)
PHONE_SKIP_RE = re.compile(
    r'平板|Tablet|MatePad|MediaPad|Galaxy\s+Tab|\bTab(?:let)?(?:\s*\d+)?\b|'
    r'\bPad(?:\s*\d+)?\b|[A-Za-z]{2,}Tab\b|[A-Za-z]{2,}Pad\b|'
    r'(?:Android|Google|Smart|Mi|Redmi|Portable)\s*TV|TV\s*(?:Box|Stick|Hub)|\bTV\b|\bOTT\b|'
    r'Set[\s-]*Top|\bTelevision\b|'
    r'\bWatch\b|\bWear(?:\s*OS)?\b|\bSmart\s*Watch\b|\bBand\b|\bBuds\b|'
    r'\bEar(?:buds|phone)\b|\bHeadphone\b|\bHeadset\b|\bSpeaker\b|\bSoundbar\b|'
    r'\bProjector\b|\bRouter\b|\bModem\b|\bChromebook\b|\bNotebook\b|\bLaptop\b|\bDesktop\b|'
    r'[A-Za-z]{2,}Book\b|\bBook\b|\bStick\b|\b(?:Streaming|Smart|TV|Starry|Allente|DNA|LKT)\s+Hub\b|'
    r'\bHTC\s+5G\s+Hub\b|\bChromebox\b|'
    r'\bMonitor\b|\bDisplay\b|\bDongle\b|\bCamera\b|\bCamcorder\b|\bBarcode\b|\bScanner\b|'
    r'\bTerminal\b|\bPOSTerminal\b|\bPOS\b|Payment\s+Terminal|Game\s+Console|Handheld|Drone|Robot|\bKiosk\b|'
    r'Android\s+Automotive|Automotive|Car\s+Head|In[-\s]?Dash|\bAuto\b|\bAutoChip\b|'
    r'e[-\s]?Reader|Kindle|BOOX|reMarkable|'
    r'ACTAB|ATAB|Kids[\s_-]?Tab|Nova[\s_-]?Tab|'
    r'Clem\s*Pad|Clear\s*Pad|MPAD|POS[\s_-]?\d|SmartPOS|SoftPOS|NebuPOS|'
    r'[A-Za-z]+Stick\b|SUNMI|PAX|Verifone|Ingenico|urovo|SEUIC|iData|Newland|Wiseasy|MoreFun|Telpo|'
    r'\bPDA\b|\bEDA[\s_-]?\d', re.I,
)

REGION_ONLY_RE = re.compile(
    r'^(?:APAC|EU|Europe|European Union|Global|India|Indonesia|Japan|Korea|South Korea|'
    r'Latin America|LATAM|Malaysia|Middle East|North America|Philippines|Russia|Saudi Arabia|'
    r'Singapore|South Africa|Thailand|Turkey|United Arab Emirates|United Kingdom|UK|USA|US|Vietnam|'
    r'国内|国行|国际|国际版|全球|印度|欧洲|欧版|英国|美国|美版|日本|日版|韩国|韩版|'
    r'东南亚|拉美|俄罗斯|沙特|阿联酋|土耳其|南非)$', re.I,
)


def normalize_label(value: str) -> str:
    """Normalize separators that otherwise defeat model-name classification."""
    return re.sub(r'\s+', ' ', str(value or '').replace('\xa0', ' ')).strip()


def classification_text(value: str) -> str:
    """Split separators/camel-case tokens for form-factor classification."""
    value = normalize_label(value)
    # Some phone Build.MODEL codes end in the literal regional suffix fTV
    # (for example LG-X170fTV); it is not a television marker.
    value = re.sub(r'(?<=\d)fTV\b', ' ftvmodelsuffix', value)
    value = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', value)
    value = re.sub(r'(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])', ' ', value)
    value = re.sub(r'[_\-\/+()]+', ' ', value)
    value = re.sub(r'\s+', ' ', value).strip()
    # ASUS PadFone is a phone-first hybrid, not a standalone tablet.
    value = re.sub(r'\bPad Fone\b', 'PadFonePhone', value, flags=re.I)
    # Nokia's PDA_sprout is an Android codename, not a handheld data terminal.
    value = re.sub(r'\bPDA sprout\b', 'PhoneSprout', value, flags=re.I)
    return value


def is_non_phone(*values: str) -> bool:
    normalized = [normalize_label(v) for v in values if normalize_label(v)]
    brand = normalized[0].lower() if normalized else ''
    # Coolpad is a phone OEM; remove only that brand token before suffix-based
    # Pad classification so legitimate Coolpad phone models stay selectable.
    if brand == 'coolpad':
        normalized = [re.sub(r'(?i)coolpad', ' ', value) for value in normalized]
    # Lenovo PHAB Plus is a large-format phone even though one Play row uses
    # the historical EveryPad codename.
    if brand == 'lenovo' and any('phab' in value.lower() for value in normalized):
        return False
    combined = ' '.join(classification_text(value) for value in normalized)
    return bool(PHONE_SKIP_RE.search(combined))


def choose_marketing_name(names: list[str], native_model: str, device_codename: str = '') -> str:
    """Pick a stable human label without treating a country/region row as a model name."""
    usable = [normalize_label(n) for n in names if normalize_label(n) and not REGION_ONLY_RE.match(normalize_label(n))]
    if not usable:
        usable = [normalize_label(native_model) or normalize_label(device_codename)]
    return sorted(set(usable), key=lambda n: (n == native_model, n.lower() != device_codename.lower(), -len(n), n.lower()))[0]

REGION_RULES = [
    ('china_mainland', r'国行|中国大陆|China mainland|\bChina\b|China Mobile|China Unicom|China Telecom|全网通|移动版|联通版|电信版|公开版|定制版'),
    ('india', r'India|印度'),
    ('global', r'Global|国际版|国际'),
    ('hong_kong', r'Hong Kong|香港|港版'),
    ('taiwan', r'Taiwan|台湾|台版'),
    ('japan', r'Japan|日本|日版'),
    ('korea', r'South Korea|Korea|韩国|韩版'),
    ('us', r'United States|\bUSA\b|\bUS\b|北美|美版'),
    ('canada', r'Canada|加拿大'),
    ('europe', r'Europe|European|欧洲|欧版'),
    ('uk', r'United Kingdom|\bUK\b|英国'),
    ('sea', r'Singapore|Malaysia|Thailand|Vietnam|Indonesia|Philippines|Southeast Asia'),
    ('latin_america', r'Latin America|\bLATAM\b|Brazil|Mexico|拉美|巴西|墨西哥'),
]

UA_TEMPLATES = {
    'schema_version': 1,
    'template_status': 'environment_baseline_not_per_model_os_capture',
    'notes': ('Android version/build id and HarmonyOS system strings are baseline template values. '
              'They are not stored as the phone model\'s real OS version and must not be reported as such.'),
    'templates': {
        'ios_wechat_8_0_81': (
            'Mozilla/5.0 (iPhone; CPU iPhone OS 27_3 like Mac OS X) AppleWebKit/605.1.15 '
            '(KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.81(0x1800512c) '
            'NetType/4G Language/zh_CN'
        ),
        'android_wechat_8_0_81': (
            'Mozilla/5.0 (Linux; Android {android_version}; {model} Build/{build_id}; wv) '
            'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/149.0.0.0 '
            'Mobile Safari/537.36 MicroMessenger/8.0.81(0x1800512c) '
            'WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'
        ),
        'ohos_wechat_8_0_81': (
            'Mozilla/5.0 (Phone; OpenHarmony 5.0) AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/132.0.0.0 Safari/537.36 ArkWeb/4.1.6.1 Mobile MicroMessenger/8.0.81 '
            'NetType/WIFI Language/zh_CN'
        ),
        'pc_wmpf_windows': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
            'MicroMessenger/7.0.20.1781(0x6700143B) WindowsWechat(0x63090a13) MiniProgramEnv/Windows'
        ),
        'diagnostic_devtools': 'Mozilla/5.0 devtools MicroMessenger/8.0.81',
    },
    'defaults': {
        'android_version': '16',
        'build_id': 'BP2A.250605.031.A3',
    },
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def slug(value: str, max_len: int = 40) -> str:
    raw = re.sub(r'[^a-z0-9]+', '-', str(value).lower()).strip('-')
    return (raw[:max_len].strip('-') or 'item')


def stable_id(prefix: str, *parts: str) -> str:
    canonical = '|'.join(str(x or '') for x in parts)
    digest = hashlib.sha1(canonical.encode('utf-8')).hexdigest()[:10]
    label = slug(parts[0] if parts else 'entry', 24)
    return '%s.%s.%s' % (prefix, label, digest)


def canonical_brand(raw: str, mobile_file: str = '', description: str = '') -> str:
    text = re.sub(r'\s+', ' ', str(raw or '').strip())
    if mobile_file == 'xiaomi.md':
        joined = (text + ' ' + (description or '')).lower()
        if 'poco' in joined:
            return 'POCO'
        if 'redmi' in joined or '红米' in joined:
            return 'Redmi'
        return 'Xiaomi'
    return BRAND_ALIASES.get(text.lower(), text)


def explicit_brand_candidates(primary: str, *source_values: str) -> list[str]:
    """Build a finite, evidence-bounded Build.BRAND candidate list.

    These values are verification hypotheses, never a claim that a source
    snapshot captured the runtime property. MobileModels file names provide a
    vendor-family mapping; a small set of known cross-brand family alternates
    covers operator/sub-brand boundaries. Google rows contribute their raw
    retail-branding spelling alongside the explicit canonical mapping.
    """
    candidates = []

    def add(value):
        value = normalize_label(value)
        if value and value not in candidates:
            candidates.append(value)

    primary = normalize_label(primary)
    add(primary)
    primary_key = primary.lower()
    for alternate in BRAND_CROSS_CANDIDATES.get(primary_key, ()):
        add(alternate)
    # Keep an explicit short family token when the retail label contains one;
    # do not manufacture case variants. If the complete evidence set exceeds
    # four values, generation defers the row instead of silently truncating it.
    short_source = re.sub(r'\([^)]*\)', ' ', primary).strip()
    short_match = re.match(r'([A-Za-z0-9]{2,})', short_source)
    short = short_match.group(1) if short_match else ''
    if short and short != primary:
        add(short)
        add(short.upper())
    for raw in source_values:
        raw_key = normalize_label(raw).lower()
        for alternate in BRAND_CROSS_CANDIDATES.get(raw_key, ()):
            add(alternate)
        add(raw)
        canonical = canonical_brand(raw)
        add(canonical)
        parenthetical = re.match(r'^(.*?)\s*\(([^)]+)\)\s*$', raw)
        if parenthetical:
            add(parenthetical.group(1))
            add(parenthetical.group(2))
    return candidates


def region_tags(text: str) -> list[str]:
    tags = []
    for key, pattern in REGION_RULES:
        if re.search(pattern, text or '', re.I):
            tags.append(key)
    return tags


def parse_model_groups(path: Path, mobile_file: str, default_brand: str, *,
                       native_fields_verified: bool = True) -> list[dict]:
    entries = []
    section = ''
    current = None
    for raw_line in path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if line.startswith('## '):
            section = line[3:].strip()
            current = None
            continue
        if SECTION_SKIP_RE.search(section):
            current = None
            continue
        if not line:
            continue
        if line.startswith('**') and line.endswith(':**'):
            title = line.strip('*').rstrip(':').strip()
            tokens = re.findall(r'`([^`]+)`', title)
            clean = re.sub(r'`[^`]*`', '', title)
            clean = re.sub(r'^\[[^\]]*\]\s*', '', clean)
            clean = re.sub(r'\(\s*\)', '', clean)
            clean = re.sub(r'\s+', ' ', clean).strip()
            if not clean or is_non_phone(default_brand, clean, ' '.join(tokens)):
                current = None
                continue
            current = {'marketing': clean, 'section': section, 'tokens': tokens}
            continue
        if not current or not line.startswith('`'):
            continue
        if ':' not in line:
            continue
        left, desc = line.split(':', 1)
        models = re.findall(r'`([^`]+)`', left)
        desc = desc.strip()
        if not models:
            continue
        if is_non_phone(default_brand, current['marketing'], desc) or SECTION_SKIP_RE.search(desc or ''):
            continue
        for native_model in models:
            native_model = native_model.strip()
            if not native_model:
                continue
            brand = canonical_brand(default_brand, mobile_file, current['marketing'] + ' ' + desc)
            if not brand:
                continue
            brand_candidates = explicit_brand_candidates(brand) if native_fields_verified else []
            multi_os = brand in ('HUAWEI', 'HONOR')
            platform = 'android'
            os_family = 'android_or_ohos' if multi_os else 'android'
            os_candidates = ['android', 'ohos'] if multi_os else ['android']
            tags = region_tags(desc + ' ' + current['marketing'])
            region_label = desc or current['marketing']
            entries.append({
                'option_id': stable_id('device', brand, native_model, current['marketing'], desc, section, mobile_file),
                'platform_family': platform,
                'brand': brand,
                'native_brand': brand,
                'brand_candidates': brand_candidates,
                'native_model': native_model,
                'marketing_name': current['marketing'],
                'series': section or '其他已收录机型',
                'region_label': region_label,
                'region_tags': tags,
                'variant_label': desc or current['marketing'],
                'hardware_id': '',
                'os_family': os_family,
                'os_candidates': os_candidates,
                'os_version_status': 'not_in_source',
                'ua_template_id': 'ohos_wechat_8_0_81' if platform == 'ohos' else 'android_wechat_8_0_81',
                'source_files': ['mobilemodels:' + mobile_file],
                'source_names': ['MobileModels'],
                'aliases': [],
                'device_codenames': [t for t in current.get('tokens', []) if t and t != current['marketing']],
                'confidence': 'brand_candidate_set' if native_fields_verified else 'unverified',
                'resolution_eligible': bool(native_fields_verified),
                'diagnostic_only': False,
                'native_fields_verified': False,
                'native_model_verified': bool(native_fields_verified),
                'native_brand_status': ('finite_brand_candidates_from_vendor_mapping'
                                        if native_fields_verified else 'missing_exact_build_brand'),
            })
    return entries


def parse_apple(path: Path, language: str) -> dict[str, dict]:
    found = {}
    section = ''
    current = None
    for raw_line in path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if line.startswith('## '):
            section = line[3:].strip()
            current = None
            continue
        if line.startswith('**') and line.endswith(':**'):
            title = line.strip('*').rstrip(':').strip()
            tokens = re.findall(r'`([^`]+)`', title)
            hwid = next((t for t in reversed(tokens) if re.match(r'^(iPhone|iPad)\d+,\d+$', t)), '')
            if not hwid:
                current = None
                continue
            clean = re.sub(r'`[^`]*`', '', title)
            clean = re.sub(r'^\[[^\]]*\]\s*', '', clean)
            clean = re.sub(r'\(\s*\)', '', clean)
            clean = re.sub(r'\s+', ' ', clean).strip()
            current = {'hardware_id': hwid, 'marketing_name': clean, 'series': section, 'variants': []}
            found.setdefault(hwid, current)
            if language == 'zh' and clean:
                found[hwid]['marketing_name_zh'] = clean
            continue
        if not current or not line.startswith('`') or ':' not in line:
            continue
        left, desc = line.split(':', 1)
        model_numbers = re.findall(r'`([^`]+)`', left)
        if not model_numbers:
            continue
        for number in model_numbers:
            current['variants'].append({
                'model_number': number.strip(),
                'description': desc.strip(),
                'region_tags': region_tags(desc),
                'language': language,
            })
    return found


def build_ios_catalog(apple_dir: Path) -> list[dict]:
    zh = parse_apple(apple_dir / 'apple_cn.md', 'zh')
    en = parse_apple(apple_dir / 'apple_all_en.md', 'en')
    all_ids = sorted(set(zh) | set(en), key=lambda x: (0 if x.startswith('iPhone') else 1, x))
    entries = []
    for hwid in all_ids:
        z = zh.get(hwid, {})
        e = en.get(hwid, {})
        marketing = z.get('marketing_name') or e.get('marketing_name') or hwid
        series = e.get('series') or z.get('series') or ('iPhone' if hwid.startswith('iPhone') else 'iPad')
        variants = (e.get('variants') or []) + (z.get('variants') or [])
        # Merge identical regulatory numbers while preserving both descriptions.
        merged = {}
        for v in variants:
            key = v['model_number']
            item = merged.setdefault(key, {'model_number': key, 'descriptions': [], 'region_tags': []})
            if v['description'] and v['description'] not in item['descriptions']:
                item['descriptions'].append(v['description'])
            for tag in v.get('region_tags') or []:
                if tag not in item['region_tags']:
                    item['region_tags'].append(tag)
        all_tags = []
        for v in merged.values():
            for tag in v['region_tags']:
                if tag not in all_tags:
                    all_tags.append(tag)
        mapped_model = IOS_UNKNOWN_MAP.get(hwid)
        native_model = mapped_model or (marketing + '<' + hwid + '>')
        entries.append({
            'option_id': 'ios.' + hwid.lower().replace(',', '_'),
            'platform_family': 'ios',
            'brand': 'iPhone',
            'native_brand': 'iPhone',
            'native_model': native_model,
            'marketing_name': marketing,
            'series': series,
            'region_label': '多地区/型号版本（候选由硬件标识生成）',
            'region_tags': all_tags,
            'variant_label': marketing + ' (' + hwid + ')',
            'variants': list(merged.values()),
            'hardware_id': hwid,
            'mapped_from_unknown': bool(mapped_model),
            'mapped_model': mapped_model or '',
            'os_family': 'ios',
            'os_candidates': ['ios'],
            'os_version_status': 'runtime',
            'ua_template_id': 'ios_wechat_8_0_81',
            'source_files': ['mobilemodels:apple_cn.md', 'mobilemodels:apple_all_en.md'],
            'source_names': ['MobileModels', 'Apple device identifiers'],
            'aliases': [],
            'device_codenames': [],
            'confidence': 'high',
            'resolution_eligible': True,
            'diagnostic_only': False,
        })
    return entries


def load_google_csv(path: Path) -> tuple[list[dict], dict]:
    raw = path.read_bytes()
    try:
        text = raw.decode('utf-16')
    except UnicodeError:
        text = raw.decode('utf-8-sig', errors='replace')
    rows = list(csv.DictReader(io.StringIO(text)))
    grouped = defaultdict(list)
    skipped_non_phone = 0
    skipped_non_phone_samples = []
    skipped_empty = 0
    for row in rows:
        brand_raw = normalize_label(row.get('Retail Branding'))
        marketing = normalize_label(row.get('Marketing Name'))
        model = normalize_label(row.get('Model'))
        device = normalize_label(row.get('Device'))
        if not brand_raw or not model:
            skipped_empty += 1
            continue
        # The CSV Model column is Build.MODEL. Some TV/tablet rows only reveal
        # their form factor there, so all four source columns take part in the
        # phone/non-phone classification.
        if is_non_phone(brand_raw, marketing, device, model):
            skipped_non_phone += 1
            if len(skipped_non_phone_samples) < 40:
                skipped_non_phone_samples.append({
                    'brand': brand_raw, 'marketing_name': marketing,
                    'device': device, 'model': model,
                })
            continue
        brand = canonical_brand(brand_raw)
        key = (brand.lower(), model)
        grouped[key].append({
            'brand': brand, 'raw_brand': brand_raw,
            'marketing': marketing or model, 'model': model, 'device': device,
        })
    by_brand_model = defaultdict(list)
    for key, rows_for_key in grouped.items():
        first = rows_for_key[0]
        brand = first['brand']
        model = first['model']
        marketing_names = sorted({r['marketing'] for r in rows_for_key if r['marketing']}, key=str.lower)
        devices = sorted({r['device'] for r in rows_for_key if r['device']})
        retail_brands = sorted({r['raw_brand'] for r in rows_for_key if r['raw_brand']}, key=str.lower)
        brand_candidates = explicit_brand_candidates(brand, *retail_brands)
        primary_marketing = choose_marketing_name(marketing_names, model, devices[0] if devices else '')
        platform = 'android'
        entry = {
            'option_id': stable_id('play', brand, model),
            'platform_family': platform,
            'brand': brand,
            'native_brand': brand,
            'brand_candidates': brand_candidates,
            'native_model': model,
            'marketing_name': primary_marketing,
            'series': 'Google Play 已认证设备',
            'region_label': '地区未在来源中区分',
            'region_tags': [],
            'variant_label': primary_marketing,
            'hardware_id': '',
            'os_family': 'android',
            'os_candidates': ['android'],
            'os_version_status': 'unknown',
            'ua_template_id': 'android_wechat_8_0_81',
            'source_files': ['google_play:supported_devices.csv'],
            'source_names': ['Google Play Supported Devices'],
            'aliases': [name for name in marketing_names if name != primary_marketing],
            'device_codenames': devices,
            'confidence': 'brand_candidate_set',
            'resolution_eligible': True,
            'diagnostic_only': False,
            'native_fields_verified': False,
            'native_model_verified': True,
            'native_brand_status': 'finite_brand_candidates_from_retail_branding_and_mapping',
        }
        by_brand_model[(brand.lower(), model)].append(entry)
    stats = {
        'rows': len(rows),
        'unique_brand_model': len(by_brand_model),
        'skipped_non_phone': skipped_non_phone,
        'skipped_empty': skipped_empty,
        'skipped_non_phone_samples': skipped_non_phone_samples,
        'classification_rule': 'all_source_columns_normalized_then_phone_form_factor_exclusions',
    }
    return [x for values in by_brand_model.values() for x in values], stats


def merge_google_into_mobile(mobile_entries: list[dict], google_entries: list[dict]) -> tuple[list[dict], list[dict]]:
    mobile_keys = {(e['brand'].lower(), e['native_model']): e for e in mobile_entries}
    google_by_key = {(e['brand'].lower(), e['native_model']): e for e in google_entries}
    merged_keys = set()
    for e in mobile_entries:
        g = google_by_key.get((e['brand'].lower(), e['native_model']))
        if g:
            merged_keys.add((g['brand'].lower(), g['native_model']))
            if 'google_play:supported_devices.csv' not in e['source_files']:
                e['source_files'].append('google_play:supported_devices.csv')
            if 'Google Play Supported Devices' not in e['source_names']:
                e['source_names'].append('Google Play Supported Devices')
            for alias in [g.get('marketing_name')] + list(g.get('aliases') or []):
                if alias and alias != e['marketing_name'] and alias not in e['aliases']:
                    e['aliases'].append(alias)
            for dev in g.get('device_codenames') or []:
                if dev and dev not in e['device_codenames']:
                    e['device_codenames'].append(dev)
            merged_brands = []
            for brand_value in list(e.get('brand_candidates') or []) + list(g.get('brand_candidates') or []):
                if brand_value and brand_value not in merged_brands:
                    merged_brands.append(brand_value)
            e['brand_candidates'] = merged_brands
    remaining_google = [g for g in google_entries if (g['brand'].lower(), g['native_model']) not in merged_keys and (g['brand'].lower(), g['native_model']) not in mobile_keys]
    return mobile_entries, remaining_google


def dedupe_entries(entries: list[dict]) -> list[dict]:
    out = []
    seen = set()
    for e in entries:
        key = (e['platform_family'], e['brand'], e['native_brand'], e['native_model'], e['marketing_name'], e['series'], e['variant_label'])
        if key in seen:
            continue
        seen.add(key)
        out.append(e)
    return out


def write_catalog(out_dir: Path, name: str, platform: str, entries: list[dict], source_info: list[dict],
                  *, deferred_entries: list[dict] | None = None, notes: str = '') -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        'schema_version': 1,
        'platform': platform,
        'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'sources': source_info,
        'entries': entries,
    }
    if deferred_entries is not None:
        payload['deferred_entries'] = deferred_entries
        payload['notes'] = notes
    (out_dir / name).write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    return {'file': name, 'count': len(entries)}


def load_form_factor_overrides(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit('form-factor overrides file not found: %s' % path)
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict) or value.get('schema_version') != 1:
        raise SystemExit('unsupported form-factor overrides schema')
    brands = value.get('brand_exclusions')
    models = value.get('model_exclusions')
    if not isinstance(brands, list) or not isinstance(models, list):
        raise SystemExit('form-factor overrides must contain brand_exclusions and model_exclusions arrays')
    for row in brands:
        if not isinstance(row, dict) or not normalize_label(row.get('brand')) or not row.get('reason'):
            raise SystemExit('invalid brand exclusion row: %r' % (row,))
    for row in models:
        if (not isinstance(row, dict) or not normalize_label(row.get('brand'))
                or not normalize_label(row.get('model')) or not row.get('reason')):
            raise SystemExit('invalid model exclusion row: %r' % (row,))
    return value


def apply_form_factor_overrides(entries: list[dict], overrides: dict) -> tuple[list[dict], dict]:
    brands = {
        normalize_label(row['brand']).lower(): row
        for row in overrides.get('brand_exclusions') or []
    }
    models = {
        (normalize_label(row['brand']).lower(), normalize_label(row['model'])): row
        for row in overrides.get('model_exclusions') or []
    }
    retained = []
    removed = []
    for entry in entries:
        brand_key = normalize_label(entry.get('brand')).lower()
        model_key = normalize_label(entry.get('native_model'))
        match = brands.get(brand_key) or models.get((brand_key, model_key))
        if match:
            removed.append({
                'option_id': entry.get('option_id'),
                'brand': entry.get('brand'),
                'model': entry.get('native_model'),
                'reason': match.get('reason'),
            })
        else:
            retained.append(entry)
    return retained, {
        'removed_count': len(removed),
        'removed_by_reason': dict(Counter(row['reason'] for row in removed)),
        'removed_samples': removed[:40],
    }


def git_info(repo: Path) -> dict:
    def run(*args):
        try:
            return subprocess.check_output(['git', '-C', str(repo), *args], text=True, stderr=subprocess.DEVNULL).strip()
        except Exception:
            return ''
    return {'commit': run('rev-parse', 'HEAD'), 'remote': run('config', '--get', 'remote.origin.url'), 'commit_time': run('show', '-s', '--format=%cI', 'HEAD')}


def main(argv=None):
    ap = argparse.ArgumentParser(description='Generate versioned SportRun device catalog')
    ap.add_argument('--mobilemodels-dir', default=r'D:\sportrun-rea-analysis\data_sources\MobileModels')
    ap.add_argument('--google-csv', default=r'D:\sportrun-rea-analysis\data_sources\supported_devices.csv')
    ap.add_argument('--form-factor-overrides', default=str(DEFAULT_FORM_FACTOR_OVERRIDES))
    ap.add_argument('--out-dir', default=str(DEFAULT_OUT))
    args = ap.parse_args(argv)
    mm_dir = Path(args.mobilemodels_dir)
    google_csv = Path(args.google_csv)
    overrides_path = Path(args.form_factor_overrides)
    out_dir = Path(args.out_dir)
    if not (mm_dir / 'brands').is_dir():
        raise SystemExit('MobileModels brands directory not found: %s' % mm_dir)
    if not google_csv.is_file():
        raise SystemExit('Google supported devices CSV not found: %s' % google_csv)
    overrides = load_form_factor_overrides(overrides_path)

    source_files = []
    for p in sorted((mm_dir / 'brands').glob('*.md')):
        source_files.append({'name': p.name, 'sha256': sha256_file(p)})
    google_hash = sha256_file(google_csv)
    overrides_hash = sha256_file(overrides_path)

    ios_entries = build_ios_catalog(mm_dir / 'brands')
    android_entries = []
    for filename, default_brand in PHONE_FILES.items():
        p = mm_dir / 'brands' / filename
        if p.exists():
            android_entries.extend(parse_model_groups(p, filename, default_brand))
    android_entries = dedupe_entries(android_entries)
    google_entries, google_stats = load_google_csv(google_csv)
    android_entries, google_remaining = merge_google_into_mobile(android_entries, google_entries)
    android_entries = dedupe_entries(android_entries + google_remaining)
    android_entries, override_stats = apply_form_factor_overrides(android_entries, overrides)

    # MobileModels records 华为智选 codes but does not identify the exact
    # Build.BRAND native property for those operator/OEM sub-brands. Preserve
    # them for coverage auditing, without admitting guessed values to the
    # selectable resolver.
    unverified_brand_entries = []
    zhixuan_path = mm_dir / 'brands' / 'zhixuan.md'
    if zhixuan_path.exists():
        unverified_brand_entries = parse_model_groups(
            zhixuan_path, 'zhixuan.md', '待核验（华为智选）', native_fields_verified=False
        )
        for entry in unverified_brand_entries:
            entry['platform_family'] = 'unverified_brand'
            entry['brand'] = '待核验（华为智选）'
            entry['native_brand'] = ''
            entry['brand_candidates'] = []
            entry['native_brand_status'] = 'missing_exact_build_brand'
            entry['deferred_reason'] = 'missing_exact_build_brand'
            entry['series'] = entry['series'] or '华为智选'

    brand_overflow_entries = []
    retained_android_entries = []
    for entry in android_entries:
        if 1 <= len(entry.get('brand_candidates') or []) <= 4:
            retained_android_entries.append(entry)
            continue
        entry['platform_family'] = 'unverified_brand_candidates'
        entry['resolution_eligible'] = False
        entry['confidence'] = 'brand_candidates_exceed_4'
        entry['deferred_reason'] = 'brand_candidates_exceed_4'
        brand_overflow_entries.append(entry)
    android_entries = retained_android_entries

    deferred_ohos = []
    for e in android_entries + brand_overflow_entries:
        if e.get('os_family') == 'android_or_ohos':
            deferred_ohos.append({
                'option_id': e['option_id'],
                'platform_family': 'ohos',
                'brand': e['brand'],
                'native_brand': e['native_brand'],
                'native_model': e['native_model'],
                'marketing_name': e['marketing_name'],
                'series': e['series'],
                'region_label': e['region_label'],
                'region_tags': e['region_tags'],
                'variant_label': e['variant_label'],
                'os_family': 'ohos',
                'os_candidates': ['ohos'],
                'os_version_status': 'not_in_source',
                'ua_template_id': 'ohos_wechat_8_0_81',
                'source_files': e['source_files'],
                'source_names': e['source_names'],
                'confidence': 'unverified_native_bridge',
                'native_fields_verified': False,
                'resolution_eligible': False,
                'diagnostic_only': False,
            })

    os_counts = Counter()
    for e in ios_entries + android_entries:
        os_counts[e['os_family']] += 1

    pc_entries = [
        {
            'option_id': 'diagnostic.pc_wmpf.windows',
            'platform_family': 'diagnostic',
            'brand': 'microsoft',
            'native_brand': 'microsoft',
            'native_model': 'microsoft',
            'marketing_name': 'PC WMPF Windows',
            'series': 'PC WMPF',
            'region_label': 'Windows',
            'region_tags': ['windows'],
            'variant_label': 'PC WMPF Windows',
            'hardware_id': '',
            'os_family': 'windows',
            'os_candidates': ['windows'],
            'os_version_status': 'runtime',
            'ua_template_id': 'pc_wmpf_windows',
            'source_files': ['reverse:flue.dll'],
            'source_names': ['REA reverse engineering'],
            'aliases': [],
            'device_codenames': [],
            'confidence': 'high',
            'resolution_eligible': True,
            'diagnostic_only': True,
        },
        {
            'option_id': 'diagnostic.devtools.ios',
            'platform_family': 'diagnostic',
            'brand': 'iPhone',
            'native_brand': 'iPhone',
            'native_model': 'iPhone',
            'marketing_name': 'DevTools 模拟 iPhone',
            'series': 'DevTools',
            'region_label': '模拟环境',
            'region_tags': ['devtools'],
            'variant_label': 'DevTools 模拟 iPhone',
            'hardware_id': '',
            'os_family': 'devtools',
            'os_candidates': ['devtools'],
            'os_version_status': 'runtime',
            'ua_template_id': 'diagnostic_devtools',
            'source_files': ['reverse:WAServiceMainContext.js'],
            'source_names': ['REA reverse engineering'],
            'aliases': [],
            'device_codenames': [],
            'confidence': 'high',
            'resolution_eligible': True,
            'diagnostic_only': True,
        },
    ]

    sources = [
        {
            'name': 'MobileModels',
            'url': 'https://github.com/KHwang9883/MobileModels',
            'license': 'CC BY-NC-SA 4.0',
            **git_info(mm_dir),
            'files': source_files,
        },
        {
            'name': 'Google Play Supported Devices',
            'url': 'https://storage.googleapis.com/play_public/supported_devices.csv',
            'sha256': google_hash,
            'bytes': google_csv.stat().st_size,
            'license': 'Public Google device-support list; no separate SPDX license is stated at the source URL',
        },
    ]
    meta = {
        'schema_version': 1,
        'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'sources': sources,
        'ios_unknown_map_count': len(IOS_UNKNOWN_MAP),
        'ios_unknown_map': IOS_UNKNOWN_MAP,
        'google': google_stats,
        'form_factor_overrides': {
            'path': 'data/device_catalog/form_factor_overrides.json',
            'sha256': overrides_hash,
            'schema_version': overrides.get('schema_version'),
            'reviewed_at': overrides.get('reviewed_at'),
            **override_stats,
        },
        'coverage_policy': {
            'mobilemodels_phone_files': sorted(k for k in PHONE_FILES if (mm_dir / 'brands' / k).exists()),
            'mobilemodels_ios_files': ['apple_cn.md', 'apple_all_en.md'],
            'mobilemodels_deferred_unverified_brand_files': ['zhixuan.md'],
            'mobilemodels_excluded_non_phone_files': [
                name for name in ('mitv_cn.md', 'mitv_global_en.md', 'xiaomi-wear.md')
                if (mm_dir / 'brands' / name).exists()
            ],
            'mobilemodels_duplicate_subset_or_language_files': [
                name for name in ('xiaomi_cn.md', 'xiaomi_en.md', 'apple_all.md')
                if (mm_dir / 'brands' / name).exists()
            ],
            'policy': (
                'Use the complete multilingual/full-region files; exclude wearable/TV-only files; '
                'merge exact native model codes with Google Play; defer rows whose exact Build.BRAND '
                'cannot be established; filter all Google source columns for recognized non-phone form factors.'
            ),
        },
        'counts': {
            'ios': len(ios_entries),
            'android': sum(1 for e in android_entries if e['platform_family'] == 'android'),
            'android_or_ohos': sum(1 for e in android_entries if e.get('os_family') == 'android_or_ohos'),
            'android_total': len(android_entries),
            'android_deferred_unverified_brand': len(unverified_brand_entries),
            'android_deferred_brand_candidates_exceed_4': len(brand_overflow_entries),
            'ohos_deferred': len(deferred_ohos),
            'ohos_eligible': 0,
            'diagnostic': len(pc_entries),
            'total_catalog': (len(ios_entries) + len(android_entries) + len(unverified_brand_entries)
                              + len(brand_overflow_entries)
                              + len(deferred_ohos) + len(pc_entries)),
            'resolution_eligible': len(ios_entries) + len(android_entries) + len(pc_entries),
            'os_counts': dict(os_counts),
        },
    }
    results = [
        write_catalog(out_dir, 'ios_models.json', 'ios', ios_entries, sources),
        write_catalog(
            out_dir, 'android_models.json', 'android', android_entries, sources,
            deferred_entries=unverified_brand_entries + brand_overflow_entries,
            notes=('deferred_entries have model codes but lack a verified native Build.BRAND or have '
                   'more than four bounded brand candidates; '
                   'they never enter the selectable resolver.'),
        ),
    ]
    ohos_payload = {
        'schema_version': 1,
        'platform': 'ohos',
        'generated_at': meta['generated_at'],
        'sources': sources,
        'entries': [],
        'deferred_entries': deferred_ohos,
        'notes': 'HarmonyOS native bridge brand/model values must be verified before entries become selectable.',
    }
    (out_dir / 'ohos_models.json').write_text(json.dumps(ohos_payload, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    results.append({'file': 'ohos_models.json', 'count': 0, 'deferred': len(deferred_ohos)})
    results.append(write_catalog(out_dir, 'pc_wmpf.json', 'diagnostic', pc_entries, sources))
    (out_dir / 'ua_templates.json').write_text(json.dumps(UA_TEMPLATES, ensure_ascii=False, indent=2), encoding='utf-8')
    (out_dir / 'catalog_metadata.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
    (out_dir / 'SOURCES.md').write_text(
        '# Device catalog sources\n\n'
        '- **MobileModels** — https://github.com/KHwang9883/MobileModels — CC BY-NC-SA 4.0.\n'
        '  Creator: KHwang9883 and MobileModels contributors. The generated catalog filters non-phone sections, '
        'normalizes vendor families, joins exact model codes, and derives option IDs; those changes are documented '
        'by the generator and metadata hashes. The MobileModels-derived portions remain subject to CC BY-NC-SA 4.0.\n'
        '- **Google Play Supported Devices** — https://storage.googleapis.com/play_public/supported_devices.csv.\n'
        '  The source supplies retail branding, marketing name, device codename, and Build.MODEL. It does not '
        'supply sales region or Android API level; generated Google-only rows therefore say the region is not '
        'distinguished by the source. Clear TV, tablet, watch, audio, automotive, camera, and other non-phone rows '
        'are excluded. Remaining source-form ambiguity stays labelled as a source candidate; read-only getHome '
        'verifies device identity and does not decide whether a product is a phone.\n'
        '- **WeChat reverse-engineering evidence** — iOS `unknown<hardware-id>` mapping, platform normalization, '
        'and HarmonyOS diagnostic rewrites. HarmonyOS native bridge brand/model values are not inferred from Android rows.\n\n'
        '- **Curated form-factor overrides** — `data/device_catalog/form_factor_overrides.json` records explicit '
        'brand/model exclusions for tablet-only OEMs, interactive displays, set-top boxes, and enterprise desk/collaboration '
        'phones whose source names do not expose form factor. Its review date, SHA-256, removed counts, and samples '
        'are recorded in `catalog_metadata.json` and checked independently by the catalog audit.\n\n'
        '`catalog_metadata.json` records source hashes, commits, filter statistics, and coverage counts. A catalog '
        'snapshot is reproducible, but no finite snapshot can guarantee coverage of every regional/OEM release sold '
        'without a model identifier in either source. MobileModels is explicitly partial for several vendors and '
        'Google Play does not carry sales region, device form factor, or OS version. Neither source captured the '
        'runtime Build.BRAND property, so eligible Android rows keep a bounded candidate list that getHome must '
        'verify; directory counts are not reported as runtime-verified coverage. Rows with no finite Build.BRAND '
        'candidate set and HarmonyOS-native rows without verified bridge fields are retained only in deferred '
        'lists and are never selectable.\n',
        encoding='utf-8',
    )
    print(json.dumps({'counts': meta['counts'], 'files': results}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
