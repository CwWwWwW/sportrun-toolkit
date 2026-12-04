from pathlib import Path
p = Path('tests/test_audit_fixes.py')
s = p.read_text(encoding='utf-8')
s = s.replace("import sys\n\nimport pytest\n", "import sys\n")
s = s.replace("    monkeypatch.setattr(webui, 'main', lambda args: calls.setdefault('args', args) or 0)\n",
              "    def fake_main(args):\n        calls['args'] = args\n        return 0\n\n    monkeypatch.setattr(webui, 'main', fake_main)\n")
p.write_text(s, encoding='utf-8')
print('test fixed')
