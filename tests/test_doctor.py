from sportrun import doctor


def test_registry_check_ok():
    r = doctor.check_registry()
    assert r['name'] == 'api-registry'
    assert r['status'] in ('ok', 'warn')


def test_decode_handles_gbk():
    assert doctor._decode('测试'.encode('gbk')) == '测试'


def test_checks_structure(monkeypatch):
    for name in ('check_python_deps', 'check_node', 'check_wmpfdebugger', 'check_wechat',
                 'check_offsets', 'check_miniapp', 'check_config', 'check_registry',
                 'check_tasks', 'check_audit'):
        monkeypatch.setattr(doctor, name, lambda n=name: {'name': n, 'status': 'ok', 'detail': 'x', 'hint': ''})
    items = doctor.checks()
    assert len(items) == 10
    assert all(i['status'] in ('ok', 'warn', 'fail') for i in items)


def test_main_json(monkeypatch, capsys):
    monkeypatch.setattr(doctor, 'checks', lambda: [{'name': 'x', 'status': 'ok', 'detail': 'ok', 'hint': ''}])
    assert doctor.main(['--json']) == 0
    out = capsys.readouterr().out
    assert '"name": "x"' in out
