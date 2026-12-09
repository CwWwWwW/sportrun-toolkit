PAGE = r'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SportRun 控制台</title>
<style>
:root{--bg:#0f172a;--panel:#111c30;--card:#1e293b;--line:#334155;--text:#e2e8f0;--muted:#94a3b8;--accent:#38bdf8;--ok:#22c55e;--warn:#f59e0b;--danger:#ef4444}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.6 -apple-system,'Segoe UI',Microsoft YaHei,sans-serif}
.layout{display:flex;min-height:100vh}
.sidebar{width:240px;flex:0 0 240px;background:#0b1220;border-right:1px solid var(--line);padding:16px 12px;position:sticky;top:0;height:100vh;overflow:auto}
.brand{font-weight:700;font-size:16px;color:#7dd3fc;padding:6px 10px 14px}
.nav-main{background:transparent;border:1px solid transparent;color:var(--text);width:100%;text-align:left;padding:10px 12px;border-radius:8px;font-weight:600;cursor:pointer;font-size:14px}
.nav-main:hover{background:#16233a}
.nav-main.active{background:#1d4ed8;color:#fff}
.sub{display:none;margin:4px 0 8px 8px;border-left:1px solid var(--line);padding-left:8px}
.sub.open{display:block}
.sub button{background:transparent;border:0;color:var(--muted);display:block;width:100%;text-align:left;padding:6px 10px;border-radius:6px;cursor:pointer;font-size:13px}
.sub button:hover{background:#16233a;color:var(--text)}
.content{flex:1;padding:20px 26px 60px;max-width:1240px}
header{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}
header h1{font-size:20px;margin:0}
header .who{color:var(--muted);font-size:13px;text-align:right;font-family:Consolas,monospace}
.panel{display:none}.panel.active{display:block}
.notice{background:rgba(245,158,11,.12);border:1px solid var(--warn);color:#fde68a;padding:10px 14px;border-radius:10px;margin-bottom:14px;font-size:13px}
.flash{background:rgba(34,197,94,.15);border:1px solid var(--ok);color:#bbf7d0;padding:10px 14px;border-radius:8px;margin-bottom:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:16px}
.card h2{font-size:16px;margin:0 0 10px;color:var(--accent)}
.card h3{font-size:14px;margin:16px 0 8px;color:#bae6fd}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:7px 9px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:500;font-size:12px}td.k{width:150px;font-weight:600}td.v{width:220px;color:#cbd5e1}
td.full{font-family:Consolas,monospace;font-size:12px;word-break:break-all}td.h{color:var(--muted);font-size:12px}
input[type=text],input[type=password],textarea,select{width:100%;background:#0b1220;border:1px solid var(--line);border-radius:8px;color:var(--text);padding:7px 9px}
textarea{resize:vertical;font-family:Consolas,monospace;font-size:12px}
button{background:var(--accent);border:0;border-radius:8px;color:#06202e;font-weight:600;padding:8px 14px;cursor:pointer}
button.ghost{background:#334155;color:var(--text)}button.danger{background:var(--danger);color:#fff}
.btn-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px}
.btn-item{background:#0b1220;border:1px solid var(--line);border-radius:10px;padding:10px}
.btn-item .action-btn{width:100%}
.btn-item .btn-state{display:block;color:var(--muted);font-size:12px;margin-top:4px}
.btn-item .btn-desc{color:var(--muted);font-size:12px;margin-top:4px}
.action-btn.primary{background:#22c55e;color:#052e16;font-size:15px;padding:12px}
pre.code{background:#0b1220;border:1px solid var(--line);border-radius:8px;padding:12px;overflow:auto;font-size:12px;color:#cbd5e1;max-height:520px;white-space:pre-wrap}
.muted{color:var(--muted)}.small{font-size:12px}
.row{display:flex;gap:10px;margin-top:12px;flex-wrap:wrap}.row input{flex:1;min-width:150px}
.inline{display:inline;margin:0}.inline button{padding:4px 10px;font-size:12px}
.current{background:#0b1220;border:1px solid var(--line);border-radius:10px;padding:14px}
.current .big{font-size:18px;color:#7dd3fc;font-family:Consolas,monospace;word-break:break-all}
.guide{color:#cbd5e1}.guide li{margin:6px 0}
code{background:#0b1220;padding:1px 6px;border-radius:4px;color:#7dd3fc}
footer{color:var(--muted);font-size:12px;text-align:center;margin-top:24px}
</style></head><body>
<div class="layout">
<nav class="sidebar">
  <div class="brand">SportRun 控制台</div>
  <button class="nav-main active" data-panel="account" data-sub="account">个人账号与设备</button>
  <div class="sub open" id="sub-account">
    <button data-panel="account" data-anchor="anchor-current">当前账号</button>
    <button data-panel="account" data-anchor="anchor-accounts">多账号管理</button>
    <button data-panel="account" data-anchor="anchor-fields">账号/签名/设备设置</button>
    <button data-panel="account" data-anchor="anchor-profiles">设备机型档案</button>
    <button data-panel="account" data-anchor="anchor-proxy">代理说明</button>
  </div>
  <button class="nav-main" data-panel="run" data-sub="run">跑步相关设置</button>
  <div class="sub" id="sub-run">
    <button data-panel="run" data-anchor="anchor-run-fields">跑步默认参数</button>
    <button data-panel="run" data-anchor="anchor-run-status">实时状态</button>
    <button data-panel="run" data-anchor="anchor-run-manual">手动操作</button>
  </div>
  <button class="nav-main" data-panel="server" data-sub="server">服务器痕迹</button>
  <div class="sub" id="sub-server">
    <button data-panel="server" data-anchor="anchor-server-view">服务端可见信息</button>
    <button data-panel="server" data-anchor="anchor-audit">本机痕迹与审计链</button>
    <button data-panel="server" data-anchor="anchor-extra">其他配置项</button>
  </div>
  <button class="nav-main" data-panel="repair" data-sub="repair">修复 / 重新部署</button>
  <div class="sub" id="sub-repair">
    <button data-panel="repair" data-anchor="anchor-quick">一键诊断 / 一键修复</button>
    <button data-panel="repair" data-anchor="anchor-status">实时状态对照</button>
    <button data-panel="repair" data-anchor="anchor-actions">全部命令按钮</button>
    <button data-panel="repair" data-anchor="anchor-output">执行输出</button>
    <button data-panel="repair" data-anchor="anchor-deploy">部署/重建指引</button>
  </div>
</nav>
<div class="content">
<header><div><h1>SportRun 控制台</h1><div class="muted small">本地图形界面 · 所有数据实时对照 · 仅监听 127.0.0.1</div></div>
<div class="who">{{identity}}<br>{{time}}</div></header>
<div class="notice">本界面完整显示配置与凭据（openid/userid/签名 key），仅限本机使用；操作前请确认账号是你本人有权限的账号。</div>
{{message}}

<!-- ================= 个人账号与设备 ================= -->
<div class="panel active" id="panel-account">
  <section class="card" id="anchor-current"><h2>当前生效账号</h2>{{current}}
    <div class="row"><button class="action-btn" data-action="creds">检测并同步当前微信凭据</button>
      <span class="btn-state" id="state-creds-account"></span></div>
    <p class="muted small">自动读取当前登录微信的 openid/userid；与配置不同就切换，旧账号保留、新账号自动录入 accounts.json。</p>
    <pre class="code" id="syncOut">（检测结果会显示在这里；需要 WMPFDebugger + 微信已打开 SportRun）</pre>
  </section>
  <section class="card"><h2>账号切换指南</h2>{{guide}}</section>
  <section class="card" id="anchor-accounts"><h2>多账号管理</h2>{{accounts}}
    <form method="post" action="/account/add" class="row">
      <input type="hidden" name="csrf" value="{{csrf}}">
      <input name="name" placeholder="别名（如 test-a）" required>
      <input name="openid" placeholder="openid（完整）" required>
      <input name="userid" placeholder="userid（完整）" required>
      <button>添加并切换</button></form>
  </section>
  <form method="post" action="/save" id="anchor-fields">
    <input type="hidden" name="csrf" value="{{csrf}}">
    <input type="hidden" name="scope" value="account">
    {{fields_account}}
    <div class="card"><h2>保存账号/签名/设备设置</h2><div class="row"><button type="submit">保存修改</button>
    <span class="muted">保存后自动收紧配置 ACL 并写审计链事件</span></div></div>
  </form>
  <section class="card" id="anchor-profiles"><h2>设备机型档案（10 个，一键一致）</h2>{{profiles}}</section>
  <section class="card" id="anchor-proxy"><h2>代理（proxies）有什么用</h2>{{proxy_help}}</section>
</div>

<!-- ================= 跑步相关设置 ================= -->
<div class="panel" id="panel-run">
  <form method="post" action="/save" id="anchor-run-fields">
    <input type="hidden" name="csrf" value="{{csrf}}">
    <input type="hidden" name="scope" value="run">
    {{fields_run}}
    <div class="card"><h2>保存跑步设置</h2><div class="row"><button type="submit">保存修改</button>
    <span class="muted">修改后立即生效；1.52km 建议用默认 6:00 配速（程序会自动压到 3-8 分钟/km 与 8 分钟内）</span></div></div>
  </form>
  <section class="card" id="anchor-run-status"><h2>实时状态</h2>
    <p>时间窗/账号：<b id="run-status-live">加载中…</b></p>
    <p class="muted">数据每 4 秒自动刷新；也可点「修复/重新部署 → 刷新实时数据」立即读取。</p>
  </section>
  <section class="card" id="anchor-run-manual"><h2>手动操作</h2>
    <div class="btn-grid">
      <div class="btn-item"><button class="action-btn" data-action="run_check">检查跑步时间窗</button><span class="btn-state" id="manual-state-run_check"></span><div class="btn-desc">sportrun run --check</div></div>
      <div class="btn-item"><button class="action-btn" data-action="run_health">立即开始健康跑</button><span class="btn-state" id="manual-state-run_health"></span><div class="btn-desc">需要 WMPFDebugger + SportRun 已打开；约 8 分钟</div></div>
      <div class="btn-item"><button class="action-btn" data-action="morning_watch">晨跑值守</button><span class="btn-state" id="manual-state-morning_watch"></span><div class="btn-desc">需要 07:00-07:45 现场刷卡</div></div>
      <div class="btn-item"><button class="action-btn" data-action="verify_compare">次数对比</button><span class="btn-state" id="manual-state-verify_compare"></span><div class="btn-desc">sportrun verify --compare</div></div>
    </div>
    <pre class="code" id="run-out">（执行输出会显示在这里）</pre>
  </section>
</div>

<!-- ================= 服务器痕迹 ================= -->
<div class="panel" id="panel-server">
  <section class="card" id="anchor-server-view"><h2>服务端能看到什么（真实出站复现）</h2>{{server_view}}</section>
  <section class="card" id="anchor-audit"><h2>本机痕迹与审计链</h2>{{recent}}
    <p class="muted">审计链可校验是否被篡改；清理痕迹请到「修复/重新部署」。</p>
  </section>
  <section class="card" id="anchor-extra"><h2>其他配置项（未隐藏）</h2>{{extra}}</section>
</div>

<!-- ================= 修复 / 重新部署 ================= -->
<div class="panel" id="panel-repair">
  <section class="card" id="anchor-quick"><h2>一键修复 / 一键诊断</h2>
    <p class="muted">遇到任何问题先点「一键诊断」；能自动修的直接点「一键修复」。修复完成后点「检测更新/状态」复核。</p>
    <div class="btn-grid">
      <div class="btn-item"><button class="action-btn primary" data-action="fix_all">一键修复</button><span class="btn-state" id="state-fix_all"></span><div class="btn-desc">自动处理残留跑步、设备型号、权限、日志、key、凭据、任务等已知问题</div></div>
      <div class="btn-item"><button class="action-btn primary" data-action="diagnose_all">一键诊断所有已知问题</button><span class="btn-state" id="state-diagnose_all"></span><div class="btn-desc">检查配置/凭据/key/API/调试器/任务/审计/残留等全部阻断项</div></div>
      <div class="btn-item"><button class="action-btn" data-action="update_check">检测更新/状态诊断</button><span class="btn-state" id="state-update_check"></span><div class="btn-desc">微信/WMPF/小程序/偏移/版本状态总览</div></div>
    </div>
  </section>
  <section class="card" id="anchor-status"><h2>实时状态对照</h2>{{status_grid}}</section>
  <section class="card" id="anchor-actions"><h2>全部命令按钮</h2>{{repair_buttons}}</section>
  <section class="card" id="anchor-output"><h2>执行输出（实时）</h2>
    <div class="row"><button class="ghost" onclick="refreshStatus()">刷新状态</button>
    <button class="ghost" id="cancelJob" onclick="cancelCurrentJob()">取消当前任务</button>
    <span class="muted" id="job-hint">点击任意按钮开始执行，输出会实时显示在下方。</span></div>
    <pre class="code" id="jobOut">（暂无输出）</pre>
  </section>
  <section class="card" id="anchor-deploy"><h2>部署 / 重新部署指引</h2>
    <ol class="guide">
      <li><b>新机器</b>：下载 Release 里的 sportrun-win-x64-v0.2.4.zip → 解压 → 双击 sportrun.exe（自动打开本页面）。</li>
      <li><b>源码方式</b>：git clone → 双击 install.cmd（或 python -m pip install -e .）→ 双击 run_gui.cmd。</li>
      <li><b>缺环境/缺 key</b>：在页面点「环境重建检查」，或命令行运行 sportrun bootstrap（源码版；绿色版请用已有 config/work 迁移）。</li>
      <li><b>更新微信/小程序后</b>：点「一键诊断」→「一键修复」→「检测更新/状态诊断」。</li>
      <li><b>卸载</b>：运行 scripts/uninstall.ps1（如果存在），或直接删除程序目录。</li>
    </ol>
    <p class="muted">所有命令行操作都已做成按钮，不需要记命令；输出和状态都会显示在本页。</p>
  </section>
</div>

<footer>sportrun web · 本地控制台</footer>
</div></div>
<script>
const CSRF = '{{csrf}}';
function showPanel(name){
  document.querySelectorAll('.panel').forEach(function(p){ p.classList.remove('active'); });
  var target = document.getElementById('panel-' + name);
  if (target) target.classList.add('active');
  document.querySelectorAll('.nav-main').forEach(function(b){
    b.classList.toggle('active', b.getAttribute('data-panel') === name);
    var sub = document.getElementById('sub-' + b.getAttribute('data-sub'));
    if (sub) sub.classList.toggle('open', b.getAttribute('data-panel') === name);
  });
  window.scrollTo(0, 0);
}
document.querySelectorAll('.nav-main').forEach(function(btn){
  btn.addEventListener('click', function(){ showPanel(btn.getAttribute('data-panel')); });
});
document.querySelectorAll('.sub button').forEach(function(btn){
  btn.addEventListener('click', function(){
    showPanel(btn.getAttribute('data-panel'));
    var anchor = document.getElementById(btn.getAttribute('data-anchor'));
    if (anchor) anchor.scrollIntoView({behavior:'smooth', block:'start'});
  });
});
function setText(id, text){ var el = document.getElementById(id); if (el) el.textContent = text; }
var currentJobId = null;
async function refreshStatus(){
  try {
    var r = await fetch('/api/status');
    var s = await r.json();
    var c = s.config || {};
    setText('st-config', (c.creds_present ? '凭据齐全' : '凭据缺失') + ' / ' + (c.keys_present ? 'key 齐全' : 'key 缺失'));
    setText('st-identity', (c.openid || '未设置') + ' / ' + (c.userid || '未设置'));
    setText('st-keys', c.keys_present ? 'datakey/linekey/schoolkey 齐全' : '缺失，请点一键修复');
    setText('st-device', (c.brand || '') + ' ' + (c.model || ''));
    setText('st-debugger', '62000=' + (s.debugger && s.debugger['62000'] ? '开' : '关') + ' / 9421=' + (s.debugger && s.debugger['9421'] ? '开' : '关'));
    setText('st-audit', s.audit && s.audit.ok ? ('正常，' + s.audit.events + ' 条事件') : '异常/未初始化');
    var lv = s.last_live || {};
    var liveText = '尚无实时数据，点「刷新实时数据」';
    if (lv && lv.personal) {
      liveText = '有效次数=' + lv.personal.validCount + '，晨跑=' + lv.personal.morningRunCount + '，里程=' + lv.personal.mileage + '，时间=' + (lv.time || '');
      if (lv.dangling) liveText += '；存在残留跑步 detailId=' + lv.dangling_detail;
    }
    setText('st-live', liveText);
    setText('run-status-live', liveText);
    var tl = s.today_local || {};
    var todayParts = [];
    if (tl.health) { todayParts.push('健康跑 ' + (tl.health.detailId || '')); }
    if (tl.morning) { todayParts.push('晨跑 ' + (tl.morning.detailId || '')); }
    setText('st-today', todayParts.length ? todayParts.join('；') : '本账号今日无本地完成标记');
    var jobs = s.jobs || [];
    if (jobs.length) {
      setText('st-jobs', jobs.slice(0,5).map(function(j){ return j.name + '(' + j.status + ')'; }).join('；'));
    } else { setText('st-jobs', '暂无任务'); }
    var busy = jobs.filter(function(j){ return j.status === 'running'; });
    setText('job-hint', busy.length ? ('正在执行：' + busy.map(function(j){return j.name;}).join('、')) : '点击任意按钮开始执行，输出会实时显示在下方。');
  } catch (e) {
    ['st-config', 'st-identity', 'st-keys', 'st-device', 'st-debugger', 'st-audit', 'st-live', 'st-jobs'].forEach(function(id){
      setText(id, '读取失败：' + e);
    });
  }
}
async function pollJob(id, outId){
  currentJobId = id;
  var pre = document.getElementById(outId || 'jobOut');
  var timer = setInterval(async function(){
    try {
      var r = await fetch('/api/job?id=' + encodeURIComponent(id));
      var j = await r.json();
      pre.textContent = j.output || (j.status === 'running' ? '（执行中…）' : '（无输出）');
      pre.scrollTop = pre.scrollHeight;
      if (j.status !== 'running') {
        clearInterval(timer);
        pre.textContent += '\n\n[任务结束 status=' + j.status + ']';
        if (j.name) { setText('state-' + j.name, j.status === 'done' ? '完成' : (j.status === 'cancelled' ? '已取消' : '失败/查看输出')); }
        currentJobId = null;
        refreshStatus();
      }
    } catch (e) { clearInterval(timer); }
  }, 1200);
}
async function cancelCurrentJob(){
  if (!currentJobId) { setText('job-hint', '当前没有正在执行的任务'); return; }
  try {
    var fd = new FormData();
    fd.append('csrf', CSRF);
    fd.append('id', currentJobId);
    var r = await fetch('/api/job/cancel', {method:'POST', body: fd});
    if (!r.ok) { throw new Error('HTTP ' + r.status); }
    var j = await r.json();
    setText('job-hint', j.cancelled ? '已请求取消当前任务…' : '任务已结束或无法取消');
  } catch (e) {
    setText('job-hint', '取消失败：' + e);
  }
}
async function runAction(action, outId){
  var btn = document.querySelector('.action-btn[data-action="' + action + '"]');
  try {
    var fd = new FormData();
    fd.append('csrf', CSRF);
    fd.append('action', action);
    setText('job-hint', '正在启动任务：' + action);
    if (btn) { btn.disabled = true; }
    setText('state-' + action, '执行中…');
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
}
document.body.addEventListener('click', function(e){
  var btn = e.target.closest ? e.target.closest('.action-btn') : null;
  if (btn) {
    var action = btn.getAttribute('data-action');
    if (action === 'creds') {
      showPanel('account');
      var anc = document.getElementById('anchor-current');
      if (anc) anc.scrollIntoView({behavior:'smooth', block:'start'});
      runAction(action, 'syncOut');
      return;
    }
    var panelOut = document.getElementById('panel-repair').classList.contains('active') ? 'jobOut' : 'run-out';
    runAction(action, panelOut);
  }
});
document.querySelectorAll('form.del-account').forEach(function(f){
  f.addEventListener('submit', function(e){
    var name = f.getAttribute('data-name') || '';
    if (!confirm('确认删除账号 ' + name + '？')) { e.preventDefault(); }
  });
});
(function(){var m=location.search.match(/panel=(run|server|repair)/); if(m){showPanel(m[1]);}})();
refreshStatus();
setInterval(refreshStatus, 4000);
</script>
</body></html>'''