#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Project-owned, portable Tor transport for strict SportRun requests.

The Expert Bundle, Tor data directory, configuration, control cookie and PID
state all live under gitignored ``work/tor``.  Strict requests only use the
project SOCKS5 port and fail closed when Tor is stopped, not bootstrapped,
verification expired, configuration changed, or the observed exit country is
inside the forbidden mainland-China set.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import socket
import subprocess
import tarfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .paths import ROOT


TOR_VERSION = '15.0.26'
TOR_ARCHIVE = 'tor-expert-bundle-windows-x86_64-%s.tar.gz' % TOR_VERSION
TOR_BUNDLE_SHA256 = 'c1988c701de2f24f7d098d1d6d7f507b58f27740d097f29c246e0524d639b252'
TOR_BUNDLE_URL = (
    'https://github.com/nefarius/TorSharp.Mirror/releases/latest/download/' + TOR_ARCHIVE
)
TOR_UPSTREAM_URL = (
    'https://dist.torproject.org/torbrowser/%s/%s' % (TOR_VERSION, TOR_ARCHIVE)
)
DEFAULT_SOCKS_PORT = 19050
DEFAULT_CONTROL_PORT = 19051
VERIFY_TTL_SECONDS = 1800
FORBIDDEN_COUNTRIES = frozenset({'CN', 'HK', 'MO', 'TW'})
DIRECT_PROXY = {'http': '', 'https': ''}

# Current built-in Snowflake bridge used when direct Tor bootstrap is blocked.
# It uses the virtual bridge address; rendezvous happens through the broker.
SNOWFLAKE_BRIDGES = (
    'Bridge snowflake 192.0.2.3:80 2B280B23E1107BB62ABFC40DDCC8824814F80A72 '
    'fingerprint=2B280B23E1107BB62ABFC40DDCC8824814F80A72 '
    'url=https://1098762253.rsc.cdn77.org/ fronts=app.datapacket.com,www.datapacket.com '
    'ice=stun:stun.epygi.com:3478,stun:stun.uls.co.za:3478,stun:stun.voipgate.com:3478,'
    'stun:stun.mixvoip.com:3478,stun:stun.telnyx.com:3478,stun:stun.hot-chilli.net:3478,'
    'stun:stun.fitauto.ru:3478,stun:stun.m-online.net:3478 utls-imitate=hellorandomizedalpn',
    'Bridge snowflake 192.0.2.4:80 8838024498816A039FCBBAB14E6F40A0843051FA '
    'fingerprint=8838024498816A039FCBBAB14E6F40A0843051FA '
    'url=https://1098762253.rsc.cdn77.org/ fronts=app.datapacket.com,www.datapacket.com '
    'ice=stun:stun.epygi.com:3478,stun:stun.uls.co.za:3478,stun:stun.voipgate.com:3478,stun:stun.mixvoip.com:3478,stun:stun.telnyx.com:3478,stun:stun.hot-chilli.net:3478,stun:stun.fitauto.ru:3478,stun:stun.m-online.net:3478 '
    'utls-imitate=hellorandomizedalpn',
)

# Public built-in bridges distributed by Tor Browser/OnionShare.  Source pin:
# onionshare/onionshare@8db0418f2c57355d22568be6a01335159bf7ab00
OBFS4_BRIDGES = (
    'Bridge obfs4 146.57.248.225:22 10A6CD36A537FCE513A322361547444B393989F0 cert=K1gDtDAIcUfeLqbstggjIw2rtgIKqdIhUlHp82XRqNSq/mtAjp1BIC9vHKJ2FAEpGssTPw iat-mode=0',
    'Bridge obfs4 209.148.46.65:443 74FAD13168806246602538555B5521A0383A1875 cert=ssH+9rP8dG2NLDN2XuFw63hIO/9MNNinLmxQDpVa+7kTOa9/m+tGWT1SmSYpQ9uTBGa6Hw iat-mode=0',
    'Bridge obfs4 212.83.43.74:443 39562501228A4D5E27FCA4C0C81A01EE23AE3EE4 cert=PBwr+S8JTVZo6MPdHnkTwXJPILWADLqfMGoVvhZClMq/Urndyd42BwX9YFJHZnBB3H0XCw iat-mode=1',
    'Bridge obfs4 212.83.43.95:443 BFE712113A72899AD685764B211FACD30FF52C31 cert=ayq0XzCwhpdysn5o0EyDUbmSOx3X/oTEbzDMvczHOdBJKlvIdHHLJGkZARtT4dcBFArPPg iat-mode=1',
    'Bridge obfs4 37.218.245.14:38224 D9A82D2F9C2F65A18407B1D2B764F130847F8B5D cert=bjRaMrr1BRiAW8IE9U5z27fQaYgOhX1UCmOpg2pFpoMvo6ZgQMzLsaTzzQNTlm7hNcb+Sg iat-mode=0',
    'Bridge obfs4 45.145.95.6:27015 C5B7CD6946FF10C5B3E89691A7D3F2C122D2117C cert=TD7PbUO0/0k6xYHMPW3vJxICfkMZNdkRrb63Zhl5j9dW3iRGiCx0A7mPhe5T2EDzQ35+Zw iat-mode=0',
    'Bridge obfs4 51.222.13.177:80 5EDAC3B810E12B01F6FD8050D2FD3E277B289A08 cert=2uplIpLQ0q9+0qMFrK5pkaYRDOe460LL9WHBvatgkuRr/SL31wBOEupaMMJ6koRE6Ld0ew iat-mode=0',
)

# Public WebTunnel bridge lines collected from the Tor bridge ecosystem.  The
# bridge address is intentionally documentation-only; the HTTPS URL is the
# actual reachable tunnel endpoint.  These entries can be overridden by a
# locally maintained bridge file when the public pool rotates.
WEBTUNNEL_BRIDGES = (
    'Bridge webtunnel [2001:db8:14c2:fde6:d1a:a0b:1594:b5d4]:443 9B39F8EFD845D1A89E223F08B887F94F63B7C486 url=https://bridge.64-83-2-102.sslip.io:8443/p/2f8c1d ver=0.0.7',
    'Bridge webtunnel [2001:db8:1957:d273:5912:5ff1:1736:59f]:443 2C1196812A276216C0F3C8322F93FD426A712480 url=https://tor.ragster.xyz/webtunnel/4wzt7AxgQuSOBg_C_uvCJChqNN51BVbb6tZI91PYEjQ ver=0.0.7',
    'Bridge webtunnel [2001:db8:2638:b1a0:f262:490b:f15c:6798]:443 FFBAE1B459A6CB5C6751F9BE72284EAB9E36CD0F url=https://steuern-sind-raub.ch/rohzaaSae8meith4oo ver=0.0.7',
    'Bridge webtunnel [2001:db8:2ce3:75bd:2da:f69f:d97a:7874]:443 CFB5DD5A5CC4AAB0435C1C5B27D46C0E2AB54C6E url=https://sexgrueselbox.ch/Tha8Iequ4Goo9ku ver=0.0.7',
    'Bridge webtunnel [2001:db8:5985:711a:a60e:61a0:1260:b42e]:443 58DA67BD879E9239FCD4A590E25118BB2118CB3C url=https://fdmf.ch/QCjqMFJumKjWgB7BFaOc04dN ver=0.0.7',
    'Bridge webtunnel [2001:db8:a78:9631:8dcc:7b37:8c1c:2c77]:443 9A5140B2C5EC60C96195E8152E5BF56954F42A3F url=https://rumblebee.site/PToEBKTcXDpeENNJfnQy1pYO ver=0.0.7',
)

WORK_DIR = ROOT / 'work' / 'tor'
STATE_PATH = WORK_DIR / 'state.json'
BUNDLE_PATH = WORK_DIR / 'bundle' / TOR_ARCHIVE
TOR_EXE = WORK_DIR / 'tor' / 'tor.exe'
LYREBIRD_EXE = WORK_DIR / 'tor' / 'pluggable_transports' / 'lyrebird.exe'
TORRC_PATH = WORK_DIR / 'torrc'
DATA_DIR = WORK_DIR / 'data'
STDOUT_LOG = WORK_DIR / 'tor-stdout.log'
NOTICE_LOG = WORK_DIR / 'tor.log'


class TorBridgeError(RuntimeError):
    """The strict project Tor route is unavailable or not proven."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec='seconds')


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _read_state() -> dict | None:
    try:
        value = json.loads(STATE_PATH.read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def _harden(path: Path) -> None:
    try:
        from . import privacy
        privacy.harden_config(path)
    except Exception:
        pass


def _write_state(state: dict) -> None:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    temporary = STATE_PATH.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(temporary, STATE_PATH)
    _harden(STATE_PATH)


def _port_open(port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection(('127.0.0.1', int(port)), timeout=timeout):
            return True
    except Exception:
        return False


def is_forbidden_country(country: str) -> bool:
    override = os.environ.get('SPORTRUN_FORBIDDEN_COUNTRIES', '').strip()
    values = ({x.strip().upper() for x in override.split(',') if x.strip()}
              if override else set(FORBIDDEN_COUNTRIES))
    return str(country or '').upper() in values


def _download_bundle(destination: Path) -> None:
    import requests

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + '.part')
    try:
        with requests.get(TOR_BUNDLE_URL, stream=True, timeout=(15, 120)) as response:
            response.raise_for_status()
            with temporary.open('wb') as stream:
                for chunk in response.iter_content(1 << 20):
                    if chunk:
                        stream.write(chunk)
        os.replace(temporary, destination)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except Exception:
            pass


def _ensure_bundle(explicit=None, force_download: bool = False) -> Path:
    source = Path(explicit).expanduser().resolve() if explicit else BUNDLE_PATH
    if force_download and not explicit:
        source = BUNDLE_PATH
        source.unlink(missing_ok=True)
    if not source.is_file() and not explicit:
        _download_bundle(source)
    if not source.is_file():
        raise TorBridgeError('Tor Expert Bundle 不存在: %s' % source)
    if _sha256_file(source) != TOR_BUNDLE_SHA256:
        raise TorBridgeError('Tor Expert Bundle SHA-256 不匹配')
    if source != BUNDLE_PATH:
        BUNDLE_PATH.parent.mkdir(parents=True, exist_ok=True)
        if not BUNDLE_PATH.is_file() or _sha256_file(BUNDLE_PATH) != TOR_BUNDLE_SHA256:
            BUNDLE_PATH.write_bytes(source.read_bytes())
    return source


def _extract_bundle(bundle: Path) -> None:
    root = WORK_DIR.resolve()
    with tarfile.open(bundle, 'r:gz') as archive:
        for member in archive.getmembers():
            name = member.name.replace('\\', '/')
            if not (name in ('tor', 'data', 'docs') or name.startswith(('tor/', 'data/', 'docs/'))):
                continue
            target = (WORK_DIR / name).resolve()
            if target != root and root not in target.parents:
                raise TorBridgeError('Tor bundle 包含不安全路径')
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise TorBridgeError('无法读取 Tor bundle 成员')
                target.write_bytes(source.read())
                os.chmod(target, 0o700 if target.name.lower().endswith('.exe') else 0o600)
    if not TOR_EXE.is_file() or not (DATA_DIR / 'geoip').is_file() or not (DATA_DIR / 'geoip6').is_file():
        raise TorBridgeError('Tor Expert Bundle 缺少 tor.exe/geoip 数据')


def _torrc(*, socks_port: int, control_port: int, transport: str) -> str:
    lines = [
        'SocksPort 127.0.0.1:%d' % int(socks_port),
        'ControlPort 127.0.0.1:%d' % int(control_port),
        'CookieAuthentication 1',
        'CookieAuthFile ./data/control_auth_cookie',
        'DataDirectory ./data',
        'GeoIPFile ./data/geoip',
        'GeoIPv6File ./data/geoip6',
        'ClientOnly 1',
        'AvoidDiskWrites 1',
        'ExcludeExitNodes {cn},{hk},{mo},{tw}',
        'MaxCircuitDirtiness 10 minutes',
        'Log notice file ./tor.log',
    ]
    if transport == 'obfs4':
        lines += [
            'ClientTransportPlugin obfs4 exec ./tor/pluggable_transports/lyrebird.exe',
            'UseBridges 1',
            *OBFS4_BRIDGES,
        ]
    elif transport == 'webtunnel':
        lines += [
            'ClientTransportPlugin webtunnel exec ./tor/pluggable_transports/lyrebird.exe',
            'UseBridges 1',
            *WEBTUNNEL_BRIDGES,
        ]
    elif transport == 'snowflake':
        lines += [
            'ClientTransportPlugin snowflake exec ./tor/pluggable_transports/lyrebird.exe',
            'UseBridges 1',
            *SNOWFLAKE_BRIDGES,
        ]
    return '\n'.join(lines) + '\n'


def _read_control_reply(stream) -> list[str]:
    lines = []
    data_block = False
    while True:
        raw = stream.readline(65536)
        if not raw:
            break
        line = raw.decode('utf-8', 'replace').rstrip('\r\n')
        if data_block:
            if line == '.':
                data_block = False
                continue
            lines.append(line)
            continue
        lines.append(line)
        # Both '-' and '+' are multiline continuation codes.  GETINFO returns
        # multi-line values with '+', so accepting only '-' silently dropped
        # circuit-status/bootstrap data.
        if len(line) >= 4 and line[3] == '+':
            data_block = True
            continue
        if len(line) < 4 or line[3] != '-':
            break
    return lines


def _control_command(state: dict, command: str, *, timeout: float = 4.0) -> list[str]:
    cookie_path = DATA_DIR / 'control_auth_cookie'
    try:
        cookie = cookie_path.read_bytes().hex()
    except Exception as exc:
        raise TorBridgeError('读取 Tor control cookie 失败: %s' % type(exc).__name__)
    with socket.create_connection(('127.0.0.1', int(state['control_port'])), timeout=timeout) as sock:
        sock.settimeout(timeout)
        stream = sock.makefile('rb')
        # Tor expects the 32-byte cookie as 64 unquoted hexadecimal chars.
        sock.sendall(('AUTHENTICATE %s\r\n' % cookie).encode('ascii'))
        auth = _read_control_reply(stream)
        if not auth or not auth[-1].startswith('250'):
            raise TorBridgeError('Tor control authentication 失败')
        sock.sendall((command.rstrip('\r\n') + '\r\n').encode('ascii'))
        reply = _read_control_reply(stream)
        if not reply or not reply[0].startswith('250'):
            raise TorBridgeError('Tor control command 失败: %s' % command.split()[0])
        return reply


def _bootstrap_progress(state: dict) -> int:
    reply = _control_command(state, 'GETINFO status/bootstrap-phase')
    text = ' '.join(reply)
    match = re.search(r'PROGRESS=(\d+)', text)
    return int(match.group(1)) if match else 0


def _bootstrap_complete(state: dict) -> bool:
    try:
        circuit = _control_command(state, 'GETINFO status/circuit-established')
        return any('circuit-established=1' in line for line in circuit)
    except Exception:
        return False


def _process_matches_project(pid: int) -> bool:
    if not pid:
        return False
    if os.name == 'nt':
        script = (
            "$p=Get-CimInstance Win32_Process -Filter 'ProcessId=%d' | Select-Object -First 1; "
            "if($p -and $p.ExecutablePath){[Console]::OutputEncoding=[Text.Encoding]::UTF8; Write-Output $p.ExecutablePath}"
        ) % int(pid)
        try:
            value = subprocess.check_output(
                ['powershell', '-NoProfile', '-Command', script],
                text=True, encoding='utf-8', errors='replace', timeout=8,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            ).strip()
            return bool(value) and Path(value).resolve() == TOR_EXE.resolve()
        except Exception:
            return False
    try:
        return Path('/proc/%d/exe' % int(pid)).resolve() == TOR_EXE.resolve()
    except Exception:
        return False


def stop() -> dict:
    state = _read_state()
    if not state:
        return {'ok': True, 'running': False}
    pid = int(state.get('pid') or 0)
    if not _process_matches_project(pid):
        state['pid'] = 0
        _write_state(state)
        return {'ok': True, 'running': False}
    if os.name == 'nt':
        subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=20)
    else:
        os.kill(pid, signal.SIGTERM)
    state['pid'] = 0
    _write_state(state)
    return {'ok': True, 'running': False}


def _launch(state: dict, timeout: int = 120) -> dict:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    log = STDOUT_LOG.open('ab')
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    process = subprocess.Popen(
        [str(TOR_EXE), '-f', str(TORRC_PATH)],
        cwd=str(WORK_DIR), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        creationflags=flags, close_fds=True,
    )
    log.close()
    state['pid'] = int(process.pid)
    _write_state(state)
    deadline = time.monotonic() + max(20, int(timeout))
    last_progress = 0
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise TorBridgeError('tor.exe 启动后退出，code=%s' % process.returncode)
        if _port_open(int(state['socks_port'])) and _port_open(int(state['control_port'])):
            try:
                last_progress = _bootstrap_progress(state)
                state['bootstrap_progress'] = last_progress
                if last_progress >= 100 and _bootstrap_complete(state):
                    state['bootstrap_progress'] = 100
                    try:
                        version_reply = _control_command(state, 'GETINFO version')
                        match = next((re.search(r'version=([^ ]+)', line) for line in version_reply
                                      if 'version=' in line), None)
                        if match:
                            state['tor_daemon_version'] = match.group(1)
                    except Exception:
                        pass
                    _write_state(state)
                    return state
            except Exception:
                pass
        time.sleep(0.5)
    state['bootstrap_progress'] = last_progress
    _write_state(state)
    stop()
    raise TorBridgeError('Tor 在 %d 秒内未完成 bootstrap（progress=%d）' % (timeout, last_progress))


def egress_country(proxy_url: str, timeout: float = 10.0) -> dict:
    import requests

    session = requests.Session()
    session.trust_env = False
    proxies = {'http': proxy_url, 'https': proxy_url}
    probes = (
        ('cloudflare', 'https://www.cloudflare.com/cdn-cgi/trace'),
        ('country.is', 'https://api.country.is/'),
        ('ifconfig.co', 'https://ifconfig.co/json'),
        ('ipapi.co', 'https://ipapi.co/json'),
        ('ipinfo.io', 'https://ipinfo.io/json'),
        ('ipwho.is', 'https://ipwho.is/'),
    )
    errors = []
    for name, url in probes:
        try:
            response = session.get(url, proxies=proxies, timeout=timeout)
            response.raise_for_status()
            country = ''
            if name == 'cloudflare':
                for line in response.text.splitlines():
                    if line.startswith('loc='):
                        country = line.split('=', 1)[1].strip().upper()
                        break
            else:
                body = response.json()
                country = str(
                    body.get('country_code') or body.get('country_iso') or body.get('country')
                    or body.get('countryCode') or ''
                ).upper()
            if re.fullmatch(r'[A-Z]{2}', country):
                return {'country': country, 'probe': name}
            errors.append('%s: no country' % name)
        except Exception as exc:
            errors.append('%s: %s' % (name, type(exc).__name__))
    raise TorBridgeError('无法确认 Tor 出口国家: ' + '; '.join(errors))


def verify(state: dict | None = None) -> dict:
    state = state or _read_state()
    if not state:
        raise TorBridgeError('Tor 尚未 provision')
    if not _port_open(int(state['socks_port'])) or not _port_open(int(state['control_port'])):
        raise TorBridgeError('Tor SOCKS/control 端口未监听')
    if not _bootstrap_complete(state):
        raise TorBridgeError('Tor 尚未建立 circuit')
    egress = egress_country(str(state['proxy_url']), timeout=15.0)
    country = egress['country']
    if is_forbidden_country(country):
        raise TorBridgeError('Tor 出口国家 %s 属于禁行地区' % country)
    now = _now()
    state.update({
        'verified_at': _iso(now),
        'verified_until': _iso(now + timedelta(seconds=VERIFY_TTL_SECONDS)),
        'country_code': country,
        'egress_probe': egress['probe'],
    })
    _write_state(state)
    return safe_summary(state)


def provision(*, bundle=None, transport: str = 'auto', socks_port: int = DEFAULT_SOCKS_PORT,
              control_port: int = DEFAULT_CONTROL_PORT, force_download: bool = False) -> dict:
    if transport not in ('auto', 'direct', 'obfs4', 'webtunnel', 'snowflake'):
        raise TorBridgeError('transport 必须是 auto/direct/obfs4/webtunnel/snowflake')
    if not (1 <= int(socks_port) <= 65535) or not (1 <= int(control_port) <= 65535):
        raise TorBridgeError('端口超出范围')
    if int(socks_port) == int(control_port):
        raise TorBridgeError('SOCKS 端口和 control 端口不能相同')
    stop()
    archive = _ensure_bundle(bundle, force_download=force_download)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _extract_bundle(archive)
    attempts = ('direct', 'webtunnel', 'snowflake', 'obfs4') if transport == 'auto' else (transport,)
    last_error = None
    for attempt in attempts:
        TORRC_PATH.write_text(_torrc(
            socks_port=int(socks_port), control_port=int(control_port), transport=attempt,
        ), encoding='utf-8')
        _harden(TORRC_PATH)
        state = {
            'schema_version': 1,
            'bundle_version': TOR_VERSION,
            'bundle_sha256': TOR_BUNDLE_SHA256,
            'tor_exe_sha256': _sha256_file(TOR_EXE),
            'torrc_sha256': _sha256_file(TORRC_PATH),
            'transport': attempt,
            'socks_port': int(socks_port),
            'control_port': int(control_port),
            'proxy_url': 'socks5h://127.0.0.1:%d' % int(socks_port),
            'pid': 0,
            'bootstrap_progress': 0,
            'verified_at': '',
            'verified_until': '',
            'country_code': '',
            'egress_probe': '',
        }
        _write_state(state)
        try:
            _launch(state, timeout=35 if attempt == 'direct' else 120)
            return verify(state)
        except Exception as exc:
            last_error = exc
            stop()
            continue
    raise TorBridgeError('Tor bootstrap/出口验证失败: %s' % last_error)


def start() -> dict:
    state = _read_state()
    if not state:
        raise TorBridgeError('Tor 尚未 provision')
    if _process_matches_project(int(state.get('pid') or 0)) and _port_open(int(state.get('socks_port') or 0)):
        valid, reason = validate_state()
        if valid:
            return safe_summary(state)
        return verify(state)
    for required in (TOR_EXE, TORRC_PATH, DATA_DIR / 'geoip', DATA_DIR / 'geoip6'):
        if not required.is_file():
            raise TorBridgeError('Tor 项目文件缺失: %s' % required.name)
    _launch(state, timeout=120 if state.get('transport') in ('obfs4', 'webtunnel', 'snowflake') else 60)
    return verify(state)


def validate_state(*, now: datetime | None = None) -> tuple[dict | None, str]:
    state = _read_state()
    if not state:
        return None, 'not_provisioned'
    for path, key in ((TOR_EXE, 'tor_exe_sha256'), (TORRC_PATH, 'torrc_sha256')):
        if not path.is_file() or _sha256_file(path) != str(state.get(key) or ''):
            return None, 'files_changed'
    if not state.get('country_code'):
        return None, 'not_verified'
    if is_forbidden_country(str(state.get('country_code') or '')):
        return None, 'forbidden_country'
    try:
        expires = datetime.fromisoformat(str(state.get('verified_until')))
    except Exception:
        return None, 'invalid_expiry'
    if expires <= (now or _now()):
        return None, 'verification_expired'
    if not _port_open(int(state.get('socks_port') or 0)) or not _port_open(int(state.get('control_port') or 0)):
        return None, 'tor_not_listening'
    try:
        progress = _bootstrap_progress(state)
        circuit = _bootstrap_complete(state)
        if progress < 100 or not circuit:
            return None, 'tor_not_bootstrapped'
    except Exception:
        return None, 'control_unreachable'
    return state, ''


def require_verified_state(*, now: datetime | None = None) -> dict:
    state, reason = validate_state(now=now)
    if state is None:
        raise TorBridgeError(
            '严格 Tor 转发不可用（%s）；运行 sportrun tor start 或 tor verify' % reason
        )
    return state


def normalize_proxy_mapping(raw) -> dict[str, str] | None:
    """Normalize an explicit legacy requests proxy mapping without external discovery."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw.strip() else None
        except Exception:
            return None
    if not isinstance(raw, dict):
        return None
    mapping = {}
    for key in ('http', 'https', 'all'):
        value = str(raw.get(key) or '').strip()
        if value:
            mapping[key] = value
    return mapping or None


def request_proxy_candidates(cfg=None, *, strict_tor=None) -> list[dict[str, str]]:
    """Return the deterministic project transport candidates.

    SportRun callers pass ``strict_tor=True`` and receive only the verified
    project Tor SOCKS mapping.  Non-strict bootstrap/setup work may use an
    explicit legacy mapping or direct, and also uses Tor when it is verified.
    """
    strict = bool((cfg or {}).get('require_tor', False)) if strict_tor is None else bool(strict_tor)
    if strict:
        state = require_verified_state()
        url = str(state['proxy_url'])
        return [{'http': url, 'https': url}]
    explicit = normalize_proxy_mapping((cfg or {}).get('proxies'))
    if explicit:
        return [explicit]
    state, _reason = validate_state()
    if state:
        url = str(state['proxy_url'])
        return [{'http': url, 'https': url}]
    return [dict(DIRECT_PROXY)]


def primary_request_proxies(cfg=None, *, strict_tor=None) -> dict[str, str]:
    return request_proxy_candidates(cfg, strict_tor=strict_tor)[0]


def request(method: str, url: str, *, cfg=None, session=None, timeout=30,
            strict_tor=None, **kwargs):
    proxies = primary_request_proxies(cfg, strict_tor=strict_tor)
    kwargs['proxies'] = proxies
    kwargs.setdefault('timeout', timeout)
    if session is not None:
        return session.request(method, url, **kwargs)
    import requests
    return requests.request(method, url, **kwargs)


def safe_summary(state: dict | None = None) -> dict:
    state = state or _read_state()
    if not state:
        return {'provisioned': False, 'available': False, 'reason': 'not_provisioned'}
    valid, reason = validate_state()
    return {
        'provisioned': True,
        'available': bool(valid),
        'reason': reason,
        'source': 'project-tor',
        'proxy_url': state.get('proxy_url'),
        'socks_port': state.get('socks_port'),
        'control_port': state.get('control_port'),
        'transport': state.get('transport'),
        'bundle_version': state.get('bundle_version') or TOR_VERSION,
        'tor_daemon_version': state.get('tor_daemon_version', ''),
        'bundle_sha256': state.get('bundle_sha256'),
        'bootstrap_progress': state.get('bootstrap_progress', 0),
        'country_code': state.get('country_code', ''),
        'verified_at': state.get('verified_at', ''),
        'verified_until': state.get('verified_until', ''),
        'portable_files': ['work/tor/tor', 'work/tor/data', 'work/tor/docs', 'work/tor/torrc', 'work/tor/state.json'],
    }
