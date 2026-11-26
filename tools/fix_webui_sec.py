from pathlib import Path
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')
s = s.replace("        ('openid', 'openid', 'text', True, '微信身份 ID，换号用下方“添加账号”或 sportrun creds', None),",
              "        ('openid', 'openid', 'secret', True, '微信身份 ID（隐藏）；换号请用下方“添加账号/切换账号”或 sportrun creds', None),")
s = s.replace("        ('userid', 'userid', 'text', True, '服务端用户 ID', None),",
              "        ('userid', 'userid', 'secret', True, '服务端用户 ID（隐藏）；换号请用下方“添加账号/切换账号”', None),")
old = '''    def _profile(self, form):
        name = form.get('preset', '')
        from . import opsec
        if name not in [p['name'] for p in opsec.PROFILE_PRESETS]:
            return '未知机型档案: %s' % html.escape(name)
        res = opsec.apply_profile(name)
        return '已套用机型档案: %s (%s %s)' % (name, res.get('brand'), res.get('model'))'''
new = '''    def _profile(self, form):
        name = form.get('preset', '')
        from . import opsec
        preset = None
        for item in opsec.PROFILE_PRESETS:
            if item['name'] == name:
                preset = item
                break
        if preset is None:
            return '未知机型档案: %s' % html.escape(name)
        cfg = load_cfg()
        cfg['brand'] = preset['brand']
        cfg['model'] = preset['model']
        cfg['ua'] = preset['ua']
        save_cfg(cfg)
        try:
            from . import privacy, opsec as _op
            privacy.harden_config(CONFIG)
            _op.audit_event('web_profile', {'profile': name})
        except Exception:
            pass
        return '已套用机型档案: %s (%s %s)' % (name, preset['brand'], preset['model'])'''
assert old in s, 'profile block missing'
s = s.replace(old, new)
s = s.replace("            privacy.harden_config()", "            privacy.harden_config(CONFIG)")
p.write_text(s, encoding='utf-8')
print('webui patched')
