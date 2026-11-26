from pathlib import Path
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')

helper = '''def render_proxy_help():
    return (''' + "'''" + '''<h3>代理是干什么用的</h3>
<ul class="guide">
<li><b>连通性</b>：直连 go.sportoa.com 被网络限制时，让请求通过代理正常发出。</li>
<li><b>测试视角</b>：用不同出口 IP 观察服务端风控/地理校验（仅限授权测试）。</li>
<li><b>服务端看到的是代理的出口 IP</b>（归属地/运营商随之变化）；普通 HTTPS 代理只能看到目标域名和 TLS SNI，
MITM 代理解密后能看到明文参数（含 openid/userid/key）——必须用自己可信的代理，公共/免费代理不要用。</li>
<li><b>代理不改变</b>：openid/userid、UA、设备指纹、签名、服务端日志；也不会让记录消失或“隐身”。</li>
<li><b>默认留空</b>：直连优先，直连失败自动尝试本机 Clash <code>127.0.0.1:7897</code>。</li>
<li><b>显式配置后</b>：只走配置的代理（保证出口 IP 固定）；代理没开时自动任务会失败——计划任务运行时代理必须在线。</li>
</ul>
<p class="muted">格式：<code>{"http":"http://127.0.0.1:7897","https":"http://127.0.0.1:7897"}</code>；留空 = 直连（失败再试本机 Clash）。</p>''' + "'''" + ''')


'''
s = s.replace('def _server_view(cfg):', helper + 'def _server_view(cfg):')
s = s.replace("('{{server_view}}', _server_view(cfg)),", "('{{server_view}}', _server_view(cfg)),\n            ('{{proxy_help}}', render_proxy_help()),")

marker = '<section class="card"><h2>安全与隐身</h2>'
assert marker in s, 'security section missing'
proxy_section = ('<section class="card"><h2>代理（proxies）有什么用</h2>{{proxy_help}}</section>\n' + marker)
s = s.replace(marker, proxy_section, 1)

s = s.replace("('proxies', '代理', 'text', False, 'JSON（如 {\\"https\\":\\"http://127.0.0.1:7897\\"}），留空=直连', None),",
              "('proxies', '代理', 'text', False, 'JSON；留空=直连（失败自动试本机 Clash 7897）；显式配置后只走该代理', None),")

p.write_text(s, encoding='utf-8')
print('proxy help added')

p = Path('tests/test_webui.py')
s = p.read_text(encoding='utf-8')
s = s.replace("    assert '未发送' in page", "    assert '未发送' in page\n    assert '代理（proxies）有什么用' in page\n    assert '出口 IP' in page")
p.write_text(s, encoding='utf-8')
print('tests updated')

p = Path('docs/USAGE.md')
s = p.read_text(encoding='utf-8')
s = s.replace('## 五、常见问题', '## 四点半、代理（proxies）的作用\n\n- **连通性**：直连被限制时通过代理正常访问 go.sportoa.com；\n- **测试视角**：用不同出口 IP 观察服务端风控（授权测试）；服务端看到的出口 IP 会变成代理 IP；\n- **限制**：普通 HTTPS 代理只看到目标域名/SNI，MITM 代理解密后能看到明文参数（含 openid/key），只能用可信代理；\n- **不改变**：openid/userid、UA、设备指纹、签名、服务端日志；\n- **默认**：留空=直连优先，失败自动尝试本机 Clash `127.0.0.1:7897`；\n- **显式配置后**：只走配置的代理，代理不在线时自动任务会失败（计划任务运行时需保持代理可用）。\n\n## 五、常见问题')
p.write_text(s, encoding='utf-8')
print('usage updated')
