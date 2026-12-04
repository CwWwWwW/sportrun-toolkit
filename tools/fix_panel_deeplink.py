from pathlib import Path
p = Path('src/sportrun/gui_page.py')
s = p.read_text(encoding='utf-8')
if "location.search.match(/panel=" not in s:
    s = s.replace("{{initial_panel}}\nrefreshStatus();",
                  "(function(){var m=location.search.match(/panel=(run|server|repair)/); if(m){showPanel(m[1]);}})();\nrefreshStatus();")
    p.write_text(s, encoding='utf-8')
    print('deep link added')
else:
    print('already added')
