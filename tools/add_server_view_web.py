from pathlib import Path
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')

helper = '''def _server_view(cfg):
    try:
        from .server_view import render_server_view
        return render_server_view(cfg)
    except Exception as e:
        return '<p class="muted">服务端可见信息渲染失败: %s</p>' % html.escape(str(e))


'''
s = s.replace('def render_page(csrf, message=\'\'):', helper + 'def render_page(csrf, message=\'\'):')

s = s.replace("            ('{{recent}}', render_recent()),", "            ('{{recent}}', render_recent()),\n            ('{{server_view}}', _server_view(cfg)),")

s = s.replace('"<p class=\\"muted\\">完整审计链可用 <code>sportrun opsec --audit-verify</code> 校验是否被篡改。</p></section>",',
              '"<p class=\\"muted\\">完整审计链可用 <code>sportrun opsec --audit-verify</code> 校验是否被篡改。</p></section>",\n"<section class=\\"card\\"><h2>服务端能看到什么（真实出站复现 + 本次将发送字段）</h2>{{server_view}}</section>",')

s = s.replace('.muted{color:var(--muted)}', '.muted{color:var(--muted)}h3{margin:18px 0 8px;font-size:14px;color:#bae6fd}pre.code{background:#0b1220;border:1px solid var(--line);border-radius:8px;padding:12px;overflow:auto;font-size:12px;color:#cbd5e1}')

p.write_text(s, encoding='utf-8')
print('webui patched with server view')

p = Path('tests/test_webui.py')
s = p.read_text(encoding='utf-8')
s = s.replace("    assert '其他配置项' in page", "    assert '其他配置项' in page\n    assert '服务端能看到什么' in page\n    assert 'Accept-Encoding' in page and 'metersArray' in page\n    assert '未发送' in page")
p.write_text(s, encoding='utf-8')
print('tests patched')

p = Path('docs/USAGE.md')
s = p.read_text(encoding='utf-8')
s = s.replace('并提供账号切换分步指南与最近切换记录。', '并提供账号切换分步指南、最近切换记录，以及「服务端能看到什么」区块（真实出站 header、本次将发送字段、metersArray 样例、已验证校验、未知项与差异）。')
p.write_text(s, encoding='utf-8')
print('docs patched')
