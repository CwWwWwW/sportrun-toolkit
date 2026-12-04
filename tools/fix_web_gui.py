from pathlib import Path

# opsec import
p = Path('src/sportrun/opsec.py')
s = p.read_text(encoding='utf-8')
s = s.replace('import hashlib, json, shutil, subprocess, sys, time',
              'import hashlib, json, shutil, subprocess, sys, threading, time')
p.write_text(s, encoding='utf-8')

# gui_page scopes + JS fixes
p = Path('src/sportrun/gui_page.py')
s = p.read_text(encoding='utf-8')
s = s.replace('<form method="post" action="/save" id="anchor-fields">\n    <input type="hidden" name="csrf" value="{{csrf}}">\n    {{fields_account}}',
              '<form method="post" action="/save" id="anchor-fields">\n    <input type="hidden" name="csrf" value="{{csrf}}">\n    <input type="hidden" name="scope" value="account">\n    {{fields_account}}')
s = s.replace('<form method="post" action="/save" id="anchor-run-fields">\n    <input type="hidden" name="csrf" value="{{csrf}}">\n    {{fields_run}}',
              '<form method="post" action="/save" id="anchor-run-fields">\n    <input type="hidden" name="csrf" value="{{csrf}}">\n    <input type="hidden" name="scope" value="run">\n    {{fields_run}}')
for aid in ('run_check', 'run_health', 'morning_watch', 'verify_compare'):
    s = s.replace('id="state-%s"' % aid, 'id="manual-state-%s"' % aid)
old = """async function refreshStatus(){"""
new = """async function refreshStatus(){"""
# append delete-confirm handler before refreshStatus() invocation at end
s = s.replace("(function(){var m=location.search.match(/panel=(run|server|repair)/); if(m){showPanel(m[1]);}})();",
              "document.querySelectorAll('form.del-account').forEach(function(f){\n  f.addEventListener('submit', function(e){\n    var name = f.getAttribute('data-name') || '';\n    if (!confirm('确认删除账号 ' + name + '？')) { e.preventDefault(); }\n  });\n});\n(function(){var m=location.search.match(/panel=(run|server|repair)/); if(m){showPanel(m[1]);}})();")
old_run = """async function runAction(action, outId){
  var fd = new FormData();
  fd.append('csrf', CSRF);
  fd.append('action', action);
  setText('job-hint', '正在启动任务：' + action);
  var r = await fetch('/api/action', {method:'POST', body: fd});
  var j = await r.json();
  if (j.id) { pollJob(j.id, outId); } else { alert('启动失败：' + JSON.stringify(j)); }
}"""
new_run = """async function runAction(action, outId){
  var btn = document.querySelector('.action-btn[data-action="' + action + '"]');
  try {
    var fd = new FormData();
    fd.append('csrf', CSRF);
    fd.append('action', action);
    setText('job-hint', '正在启动任务：' + action);
    if (btn) { btn.disabled = true; }
    var r = await fetch('/api/action', {method:'POST', body: fd});
    if (!r.ok) { throw new Error('HTTP ' + r.status); }
    var j = await r.json();
    if (j.id) { pollJob(j.id, outId); }
    else { throw new Error(JSON.stringify(j)); }
  } catch (e) {
    setText('job-hint', '启动失败：' + e);
    var pre = document.getElementById(outId || 'jobOut');
    if (pre) { pre.textContent = '启动失败：' + e; }
  } finally {
    if (btn) { btn.disabled = false; }
  }
}"""
assert old_run in s
s = s.replace(old_run, new_run)
old_poll = """      pre.textContent = j.output || '（执行中…）';"""
new_poll = """      pre.textContent = j.output || (j.status === 'running' ? '（执行中…）' : '（无输出）');"""
assert old_poll in s
s = s.replace(old_poll, new_poll)
old_catch = """  } catch (e) {
    setText('st-config', '状态读取失败：' + e);
  }"""
new_catch = """  } catch (e) {
    ['st-config', 'st-identity', 'st-keys', 'st-device', 'st-debugger', 'st-audit', 'st-live', 'st-jobs'].forEach(function(id){
      setText(id, '读取失败：' + e);
    });
  }"""
assert old_catch in s
s = s.replace(old_catch, new_catch)
p.write_text(s, encoding='utf-8')
print('gui_page patched')
