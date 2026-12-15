#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""便携式 VPS SSH SOCKS5 隧道启动器。

所有路径都相对于本文件所在的程序目录，不写死用户目录：
    <程序目录>/config/ssh_proxy.json   隧道配置
    <程序目录>/work/ssh_socks_proxy.pid  运行时 PID
    <程序目录>/work/ssh_socks_proxy.log  运行时日志

用法：
    python tools/ssh_socks_proxy.py start
    python tools/ssh_socks_proxy.py status
    python tools/ssh_socks_proxy.py check
    python tools/ssh_socks_proxy.py stop
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / 'config' / 'ssh_proxy.json'
WORK = ROOT / 'work'
PID_FILE = WORK / 'ssh_socks_proxy.pid'
LOG_FILE = WORK / 'ssh_socks_proxy.log'


def _load(path):
    if not path.exists():
        raise SystemExit('配置文件不存在: %s（可从 config/ssh_proxy.example.json 复制）' % path)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except Exception as e:
        raise SystemExit('配置文件不是合法 JSON: %s' % e)
    if not isinstance(data, dict):
        raise SystemExit('配置文件必须是 JSON 对象')
    return data


def _need(data, key):
    value = str(data.get(key) or '').strip()
    if not value:
        raise SystemExit('配置缺少字段: %s' % key)
    if value.startswith('YOUR_'):
        raise SystemExit('配置字段仍是占位符: %s（请填真实 VPS 信息）' % key)
    return value


def _port(data):
    try:
        port = int(data.get('socks_port') or 1080)
    except Exception:
        raise SystemExit('socks_port 必须是整数')
    if not 1 <= port <= 65535:
        raise SystemExit('socks_port 超出范围')
    return port


def _ssh_port(data):
    try:
        port = int(data.get('ssh_port') or 22)
    except Exception:
        raise SystemExit('ssh_port 必须是整数')
    if not 1 <= port <= 65535:
        raise SystemExit('ssh_port 超出范围')
    return port


def _identity(data):
    value = str(data.get('identity_file') or '').strip()
    if not value:
        raise SystemExit('配置缺少 identity_file（本启动器只做密钥登录，避免后台卡在密码提示）')
    p = Path(value)
    if not p.is_absolute():
        p = ROOT / p
    if not p.exists():
        raise SystemExit('SSH 私钥不存在: %s' % p)
    return p


def _port_open(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.5):
            return True
    except OSError:
        return False


def _read_pid():
    try:
        return int(PID_FILE.read_text(encoding='utf-8').strip())
    except Exception:
        return None


def _alive(pid):
    if not pid:
        return False
    if os.name == 'nt':
        r = subprocess.run(['tasklist', '/FI', 'PID eq %d' % pid],
                           capture_output=True, text=True)
        return str(pid) in (r.stdout or '')
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _proxy_urls(port):
    url = 'socks5h://127.0.0.1:%d' % port
    return {'http': url, 'https': url}


def cmd_start(args):
    data = _load(args.config)
    host = _need(data, 'host')
    user = _need(data, 'user')
    ssh_port = _ssh_port(data)
    socks_port = _port(data)
    identity = _identity(data)
    extra = data.get('extra_args') or []
    if not isinstance(extra, list) or any(not isinstance(x, str) for x in extra):
        raise SystemExit('extra_args 必须是字符串数组')
    if _port_open(socks_port):
        raise SystemExit('本地 127.0.0.1:%d 已在监听；先 stop 或修改 socks_port' % socks_port)
    try:
        subprocess.run(['ssh', '-V'], capture_output=True, timeout=10)
    except Exception:
        raise SystemExit('找不到 ssh 命令；请安装 OpenSSH Client')
    WORK.mkdir(parents=True, exist_ok=True)
    cmd = [
        'ssh', '-N', '-D', '127.0.0.1:%d' % socks_port, '-p', str(ssh_port),
        '-o', 'BatchMode=yes', '-o', 'ExitOnForwardFailure=yes',
        '-o', 'ConnectTimeout=%d' % int(data.get('connect_timeout') or 10),
        '-o', 'ServerAliveInterval=30', '-o', 'ServerAliveCountMax=3',
        '-o', 'StrictHostKeyChecking=accept-new',
        '-i', str(identity), '%s@%s' % (user, host),
    ] + extra
    log = open(LOG_FILE, 'ab')
    kwargs = {'stdin': subprocess.DEVNULL, 'stdout': log, 'stderr': subprocess.STDOUT,
              'cwd': str(ROOT)}
    if os.name == 'nt':
        kwargs['creationflags'] = 0x00000008 | 0x00000200
    else:
        kwargs['start_new_session'] = True
    proc = subprocess.Popen(cmd, **kwargs)
    log.close()
    PID_FILE.write_text(str(proc.pid), encoding='utf-8')
    deadline = time.time() + max(3, int(data.get('connect_timeout') or 10))
    while time.time() < deadline:
        if _port_open(socks_port):
            print('SSH SOCKS5 已启动: 127.0.0.1:%d (pid=%d)' % (socks_port, proc.pid))
            return 0
        if proc.poll() is not None:
            break
        time.sleep(0.5)
    try:
        proc.kill()
    except Exception:
        pass
    try:
        PID_FILE.unlink()
    except Exception:
        pass
    tail = ''
    try:
        tail = LOG_FILE.read_text(encoding='utf-8', errors='replace')[-2000:]
    except Exception:
        pass
    print('SSH SOCKS5 启动失败。日志尾部:\n%s' % tail)
    return 1


def cmd_stop(args):
    data = _load(args.config) if args.config.exists() else {}
    socks_port = _port(data) if data else 1080
    pid = _read_pid()
    if not pid:
        print('没有 PID 文件；如果端口仍在监听，请手动检查')
        return 1
    if os.name == 'nt':
        subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True)
    else:
        try:
            os.kill(pid, 15)
        except OSError:
            pass
    try:
        PID_FILE.unlink()
    except Exception:
        pass
    print('已停止 pid=%d（若端口仍监听，请检查是否还有其它 ssh 进程）' % pid)
    return 0


def cmd_status(args):
    data = _load(args.config) if args.config.exists() else {}
    socks_port = _port(data) if data else 1080
    pid = _read_pid()
    running = _port_open(socks_port)
    print('pid=%s alive=%s socks=127.0.0.1:%d listening=%s' % (
        pid, _alive(pid), socks_port, running))
    return 0 if running else 1


def cmd_check(args):
    data = _load(args.config)
    socks_port = _port(data)
    if not _port_open(socks_port):
        raise SystemExit('本地 SOCKS 端口未监听，先 start')
    try:
        import requests
    except Exception as e:
        raise SystemExit('requests 不可用: %s' % e)
    try:
        r = requests.get('https://api.ipify.org?format=json',
                         proxies=_proxy_urls(socks_port), timeout=15)
        print('代理出口查询: %s' % r.text.strip())
    except Exception as e:
        raise SystemExit('通过代理查询出口失败: %s' % e)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description='SportRun VPS SSH SOCKS5 隧道')
    ap.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('start', 'stop', 'status', 'check'):
        sp = sub.add_parser(name)
        sp.set_defaults(func=globals()['cmd_' + name])
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
