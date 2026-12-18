#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""Clash Verge/Mihomo forwarding adapter used by every outbound request.

The adapter deliberately does not start another unauthenticated proxy server.
Mihomo's mixed-port is already an HTTP/CONNECT + SOCKS proxy.  This module
discovers the current port through Verge's read-only named-pipe controller and
returns a requests/urllib-compatible forwarding interface for project callers.

Priority:
1. explicit ``config/sportrun.json`` ``proxies`` (keeps an existing fixed egress);
2. ``SPORTRUN_PROXY_URL`` environment override;
3. Clash Verge/Mihomo named pipe (default ``\\.\pipe\verge-mihomo``);
4. conventional loopback mixed ports;
5. direct with environment proxies disabled.

Only GET /version and /configs are read from the controller.  Subscription
URLs, controller secrets, proxies and rules are never written or logged.
"""
from __future__ import annotations

import json
import os
import socket
import threading
from dataclasses import dataclass
from urllib.parse import urlsplit


DEFAULT_CLASH_PIPE = r"\\.\pipe\verge-mihomo"
DEFAULT_CLASH_PORTS = (7897, 7890, 7891)
ENV_PIPE = 'SPORTRUN_CLASH_PIPE'
ENV_PROXY_URL = 'SPORTRUN_PROXY_URL'
ENV_AUTO = 'SPORTRUN_PROXY_AUTO'
DIRECT_PROXY = {'http': '', 'https': ''}
_PROXY_SCHEMES = {'http', 'https', 'socks5', 'socks5h'}


@dataclass(frozen=True)
class ProxyEndpoint:
    url: str
    source: str
    mode: str = ''
    core_version: str = ''
    mixed_port: int = 0
    http_port: int = 0
    socks_port: int = 0
    redir_port: int = 0
    allow_lan: bool = False
    pipe_path: str = ''

    @property
    def requests_mapping(self) -> dict[str, str]:
        return {'http': self.url, 'https': self.url}

    def safe_dict(self) -> dict:
        return {
            'available': True,
            'source': self.source,
            'proxy_url': redact_proxy_url(self.url),
            'mode': self.mode,
            'core_version': self.core_version,
            'ports': {
                'mixed': self.mixed_port,
                'http': self.http_port,
                'socks': self.socks_port,
                'redir': self.redir_port,
            },
            'allow_lan': self.allow_lan,
            'controller': self.pipe_path,
        }


def normalize_proxy_mapping(raw) -> dict[str, str] | None:
    """Normalize the project's explicit requests-compatible proxy mapping."""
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
        if not value:
            continue
        parsed = _parse_proxy_url(value)
        if parsed:
            mapping[key] = value
    return mapping or None


def _parse_proxy_url(url: str):
    try:
        parsed = urlsplit(str(url))
        if parsed.scheme.lower() not in _PROXY_SCHEMES or not parsed.hostname or not parsed.port:
            return None
        return parsed
    except Exception:
        return None


def redact_proxy_url(url: str) -> str:
    parsed = _parse_proxy_url(url)
    if not parsed:
        return str(url or '')
    host = parsed.hostname or ''
    if ':' in host and not host.startswith('['):
        host = '[%s]' % host
    return '%s://%s:%d' % (parsed.scheme, host, parsed.port)


def _port_open(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((str(host), int(port)), timeout=float(timeout)):
            return True
    except Exception:
        return False


def _pipe_get_json(pipe_path: str, path: str, timeout: float = 2.0):
    """Read one GET response from Mihomo's Windows named-pipe controller."""
    if not path.startswith('/') or len(path) > 128:
        return None
    result = {}

    def worker():
        try:
            with open(pipe_path, 'r+b', buffering=0) as pipe:
                request = (
                    'GET %s HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n' % path
                ).encode('ascii')
                pipe.write(request)
                chunks = []
                total = 0
                while total < 1_048_576:
                    chunk = pipe.read(65536)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                result['raw'] = b''.join(chunks)
        except Exception as exc:
            result['error'] = type(exc).__name__

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(float(timeout))
    if thread.is_alive() or 'raw' not in result:
        return None
    try:
        head, body = result['raw'].split(b'\r\n\r\n', 1)
        status_line = head.split(b'\r\n', 1)[0]
        parts = status_line.split()
        if len(parts) < 2 or parts[1] != b'200':
            return None
        value = json.loads(body.decode('utf-8'))
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def _env_value(env, name: str, default: str = '') -> str:
    return str((env if env is not None else os.environ).get(name) or default).strip()


def _env_proxy_enabled(env) -> bool:
    value = _env_value(env, ENV_AUTO, '1').lower()
    return value not in ('0', 'false', 'no', 'off', 'disabled')


def discover_clash_verge(*, env=None, pipe_getter=None, port_probe=None) -> ProxyEndpoint | None:
    """Discover Mihomo's current mixed/HTTP/SOCKS port without using a secret."""
    if not _env_proxy_enabled(env):
        return None
    pipe_path = _env_value(env, ENV_PIPE, DEFAULT_CLASH_PIPE)
    getter = pipe_getter or _pipe_get_json
    probe = port_probe or _port_open
    configs = None
    try:
        configs = getter(pipe_path, '/configs')
    except Exception:
        configs = None
    if isinstance(configs, dict):
        mixed = int(configs.get('mixed-port') or 0)
        http_port = int(configs.get('port') or 0)
        socks = int(configs.get('socks-port') or 0)
        if mixed > 0 and probe('127.0.0.1', mixed):
            selected_port, scheme = mixed, 'http'
        elif http_port > 0 and probe('127.0.0.1', http_port):
            selected_port, scheme = http_port, 'http'
        elif socks > 0 and probe('127.0.0.1', socks):
            selected_port, scheme = socks, 'socks5h'
        else:
            selected_port = 0
            scheme = ''
        if selected_port:
            version = {}
            try:
                version = getter(pipe_path, '/version') or {}
            except Exception:
                version = {}
            return ProxyEndpoint(
                url='%s://127.0.0.1:%d' % (scheme, selected_port),
                source='clash-verge-pipe',
                mode=str(configs.get('mode') or ''),
                core_version=str((version or {}).get('version') or ''),
                mixed_port=mixed,
                http_port=http_port,
                socks_port=socks,
                redir_port=int(configs.get('redir-port') or 0),
                allow_lan=bool(configs.get('allow-lan', False)),
                pipe_path=pipe_path,
            )
    for port in DEFAULT_CLASH_PORTS:
        if probe('127.0.0.1', port):
            return ProxyEndpoint(
                url='http://127.0.0.1:%d' % port,
                source='clash-loopback-fallback',
                mixed_port=port,
            )
    return None


def explicit_env_endpoint(env=None) -> ProxyEndpoint | None:
    url = _env_value(env, ENV_PROXY_URL)
    parsed = _parse_proxy_url(url)
    if not parsed:
        return None
    return ProxyEndpoint(url=url, source='environment')


def resolve_endpoint(cfg=None, *, env=None, pipe_getter=None, port_probe=None) -> ProxyEndpoint | None:
    cfg_proxies = normalize_proxy_mapping((cfg or {}).get('proxies'))
    if cfg_proxies:
        url = cfg_proxies.get('https') or cfg_proxies.get('http') or cfg_proxies.get('all') or ''
        parsed = _parse_proxy_url(url)
        if parsed:
            return ProxyEndpoint(
                url=url,
                source='project-config',
                mixed_port=parsed.port,
            )
    endpoint = explicit_env_endpoint(env)
    if endpoint:
        return endpoint
    return discover_clash_verge(env=env, pipe_getter=pipe_getter, port_probe=port_probe)


def request_proxy_candidates(cfg=None, *, direct_first: bool = False, env=None,
                             pipe_getter=None, port_probe=None) -> list[dict[str, str]]:
    """Return requests proxy mappings in the order callers should try them.

    Explicit project configuration remains exclusive to keep the egress IP
    stable.  Auto-discovered Clash routes first and intentionally-direct is a
    deterministic fallback with environment proxies disabled.
    """
    cfg_proxies = normalize_proxy_mapping((cfg or {}).get('proxies'))
    if cfg_proxies:
        return [cfg_proxies]
    endpoint = explicit_env_endpoint(env)
    if endpoint:
        return [endpoint.requests_mapping]
    endpoint = discover_clash_verge(env=env, pipe_getter=pipe_getter, port_probe=port_probe)
    if endpoint:
        clash = endpoint.requests_mapping
        direct = dict(DIRECT_PROXY)
        return [direct, clash] if direct_first else [clash, direct]
    return [dict(DIRECT_PROXY)]


def primary_request_proxies(cfg=None, **kwargs) -> dict[str, str]:
    return request_proxy_candidates(cfg, **kwargs)[0]


def request(method: str, url: str, *, cfg=None, session=None, timeout=30, **kwargs):
    """Forward one request through the resolved project/Clash interface."""
    proxies = primary_request_proxies(cfg)
    kwargs['proxies'] = proxies
    kwargs.setdefault('timeout', timeout)
    if session is not None:
        return session.request(method, url, **kwargs)
    import requests
    return requests.request(method, url, **kwargs)


def status(cfg=None, *, env=None, pipe_getter=None, port_probe=None) -> dict:
    """Return a credential-free view of explicit, Clash and effective routing."""
    probe = port_probe or _port_open
    explicit = normalize_proxy_mapping((cfg or {}).get('proxies'))
    clash = discover_clash_verge(env=env, pipe_getter=pipe_getter, port_probe=probe)
    env_endpoint = explicit_env_endpoint(env)
    effective = resolve_endpoint(cfg, env=env, pipe_getter=pipe_getter, port_probe=probe)
    effective_available = False
    if effective:
        parsed = _parse_proxy_url(effective.url)
        effective_available = bool(parsed and probe(parsed.hostname, parsed.port))
    return {
        'available': effective_available,
        'effective_source': effective.source if effective else 'direct',
        'proxy_url': redact_proxy_url(effective.url) if effective else None,
        'explicit_config': {
            'configured': bool(explicit),
            'proxy_url': redact_proxy_url(explicit.get('https') or explicit.get('http') or explicit.get('all') or '')
            if explicit else None,
        },
        'environment_override': env_endpoint.safe_dict() if env_endpoint else None,
        'clash_verge': clash.safe_dict() if clash else {
            'available': False,
            'pipe': _env_value(env, ENV_PIPE, DEFAULT_CLASH_PIPE),
        },
    }
