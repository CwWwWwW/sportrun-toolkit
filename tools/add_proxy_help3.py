from pathlib import Path

p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')

if 'def _proxy_help():' not in s:
    helper = '''def _proxy_help():
    try:
        from .proxy_help import render as _render_proxy_help
        return _render_proxy_help()
    except Exception as e:
        return '<p class="muted">代理说明渲染失败: %s</p>' % html.escape(str(e))


'''
    s = s.replace('def _server_view(cfg):', helper + 'def _server_view(cfg):', 1)
    s = s.replace("('{{server_view}}', _server_view(cfg)),",
                  "('{{server_view}}', _server_view(cfg)),\n            ('{{proxy_help}}', _proxy_help()),")
    marker = '<section class="card"><h2>设备机型档案'
    assert marker in s, 'device profiles section missing'
    s = s.replace(marker, '<section class="card"><h2>代理（proxies）有什么用</h2>{{proxy_help}}</section>\n' + marker, 1)
    p.write_text(s, encoding='utf-8')
    print('webui proxy section inserted')
else:
    print('helper already present')

t = Path('tests/test_webui.py')
ts = t.read_text(encoding='utf-8')
if '代理（proxies）有什么用' not in ts:
    ts = ts.replace("    assert '未发送' in page",
                    "    assert '未发送' in page\n    assert '代理（proxies）有什么用' in page\n    assert '出口 IP' in page")
    t.write_text(ts, encoding='utf-8')
    print('tests updated')
else:
    print('tests already updated')

u = Path('docs/USAGE.md')
us = u.read_text(encoding='utf-8')
if '代理（proxies）的作用' not in us:
    us = us.replace('## 五、常见问题', '''## 四点半、代理（proxies）的作用

- 连通性：直连被限制时通过代理正常访问 go.sportoa.com；
- 测试视角：用不同出口 IP 观察服务端风控（授权测试）；服务端看到的出口 IP 会变成代理 IP；
- 限制：普通 HTTPS 代理只看到目标域名/SNI，MITM 代理解密后能看到明文参数（含 openid/key），只能用可信代理；
- 不改变：openid/userid、UA、设备指纹、签名、服务端日志；
- 默认：留空=直连优先，失败自动尝试本机 Clash 127.0.0.1:7897；
- 显式配置后：只走配置的代理，代理不在线时自动任务会失败（计划任务运行时需保持代理可用）。

## 五、常见问题''')
    u.write_text(us, encoding='utf-8')
    print('usage updated')
else:
    print('usage already updated')
