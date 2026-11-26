from pathlib import Path
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')
s = s.replace("    covered = {f[0] for _, fields in FIELD_GROUPS for f in fields}\n", '')
start = s.index('def render_accounts():')
end = s.index('def render_profile_table():')
new = '''def render_accounts(csrf):
    data = load_accounts()
    active = data.get('active') or ''
    rows = []
    for name, acc in (data.get('accounts') or {}).items():
        is_active = name == active
        safe_name = html.escape(name)
        rows.append(
            '<tr class=\"%s\"><td><b>%s</b>%s</td><td class=\"full\">%s</td><td class=\"full\">%s</td>'
            '<td><form method=\"post\" action=\"/account/use\" class=\"inline\">'
            '<input type=\"hidden\" name=\"csrf\" value=\"%s\">'
            '<input type=\"hidden\" name=\"name\" value=\"%s\">'
            '<button>切换</button></form></td>'
            '<td><form method=\"post\" action=\"/account/delete\" class=\"inline\"'
            ' onsubmit=\"return confirm(&#39;确认删除账号 %s？&#39;)\">'
            '<input type=\"hidden\" name=\"csrf\" value=\"%s\">'
            '<input type=\"hidden\" name=\"name\" value=\"%s\">'
            '<button class=\"danger\">删除</button></form></td></tr>' % (
                'active' if is_active else '', safe_name, '（当前）' if is_active else '',
                html.escape(str(acc.get('openid', ''))), html.escape(str(acc.get('userid', ''))),
                csrf, safe_name, safe_name, csrf, safe_name))
    if not rows:
        rows.append('<tr><td colspan=\"5\" class=\"muted\">暂无已保存账号；当前身份来自上方 config 里的 openid/userid。</td></tr>')
    opts = ''.join('<option value=\"%s\">%s</option>' % (html.escape(n), html.escape(n))
                   for n in (data.get('accounts') or {}))
    use_form = ('<form method=\"post\" action=\"/account/use\" class=\"row\">'
                '<input type=\"hidden\" name=\"csrf\" value=\"%s\">%s'
                '<button>切换到选中账号</button></form>') % (csrf, opts)
    table = ('<table><tr><th>名称</th><th>openid（完整）</th><th>userid（完整）</th><th>操作</th><th>删除</th></tr>%s</table>'
             % ('\\n'.join(rows)))
    return table + use_form


'''
s = s[:start] + new + s[end:]
s = s.replace("            ('{{accounts}}', render_accounts()),", "            ('{{accounts}}', render_accounts(csrf)),")
p.write_text(s, encoding='utf-8')
print('render_accounts fixed')
