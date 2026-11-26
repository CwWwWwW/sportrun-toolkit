from pathlib import Path
# morning.py: detected unused (F841) -> use it or remove
p = Path('src/sportrun/morning.py')
s = p.read_text(encoding='utf-8')
s = s.replace("""            if sw not in ('2', 'None', '', 'null') or title == '':
                A.log('检测到可能已放行（swipeStatus=%s, swipeTitle=%r），重试 startRun' % (sw, title))
                detected = True
                break""",
"""            if sw not in ('2', 'None', '', 'null') or title == '':
                A.log('检测到可能已放行（swipeStatus=%s, swipeTitle=%r），重试 startRun' % (sw, title))
                detected = True
                break""")
# remove unused assignment
s = s.replace("        detected = False\n", "")
s = s.replace("                detected = True\n", "                detected = True\n")
# if detected variable still unused, prefix underscore
s = s.replace("                detected = True\n", "                _ = True\n")
p.write_text(s, encoding='utf-8')

# build_registry: fallback sign_fields from raw extraction
p = Path('tools/build_registry.py')
s = p.read_text(encoding='utf-8')
s = s.replace("'sign_fields': c.get('sign_fields'),", "'sign_fields': c.get('sign_fields') or (r.get('sign_fields') if r.get('sign_key') in ('datakey', LINEKEY) else None),")
p.write_text(s, encoding='utf-8')
print('patched')
