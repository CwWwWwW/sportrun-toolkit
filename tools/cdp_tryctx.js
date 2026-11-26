const WS = require('C:/Users/PC/Documents/deepseek-harness/default-workspace/sportrun/work/WMPFDebugger-main/node_modules/ws');
const fs = require('fs');
const url = 'ws://127.0.0.1:62000';
const actionsFile = process.argv[2] || 'work/cdp_actions.json';
const cfg = JSON.parse(fs.readFileSync(actionsFile, 'utf8'));
const LOGFILE = 'work/cdp_console.log';
try { fs.writeFileSync(LOGFILE, ''); } catch(e) {}
const ws = new WS(url);
let id = 1;
const pending = new Map();
const contexts = [];
let appCtx = null;

function call(method, params, timeoutMs) {
  const myId = id++;
  return new Promise((resolve) => {
    const timer = setTimeout(() => { pending.delete(myId); resolve({ timeout: true }); }, timeoutMs || 4000);
    pending.set(myId, { resolve, timer, method });
    ws.send(JSON.stringify({ id: myId, method, params: params || {} }));
  });
}
function evaluate(expr, ctxId) { return call('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true, userGesture: true, contextId: ctxId }); }
const PROBE = "(function(){try{var ok=(typeof getApp==='function')&&!!getApp();return JSON.stringify({wxt:typeof wx,app:typeof getApp,ok:ok,gd:(typeof getApp==='function'&&getApp())?Object.keys(getApp().globalData||{}).length:null});}catch(e){return 'E:'+e}})()";

function onMessage(data) {
  let m; try { m = JSON.parse(data.toString()); } catch(e) { return; }
  if (m.method === 'Runtime.executionContextCreated') { contexts.push(m.params.context); return; }
  if (m.method === 'Runtime.consoleAPICalled') {
    const args = (m.params.args || []).map(a => a.value !== undefined ? a.value : (a.description !== undefined ? a.description : a.type));
    const line = 'CONSOLE[' + m.params.type + '] ' + String(args.join(' ')).slice(0, 8000);
    console.log(line.slice(0, 1200));
    try { fs.appendFileSync(LOGFILE, line + '\n'); } catch(e) {}
    return;
  }
  if (m.id) { const p = pending.get(m.id); if (p) { pending.delete(m.id); clearTimeout(p.timer); p.resolve(m); } }
}

async function main() {
  await new Promise((res, rej) => { ws.on('open', res); ws.on('error', rej); });
  ws.on('message', onMessage);
  await call('Runtime.enable', {}, 3000);
  await new Promise(r => setTimeout(r, 600));
  const tryIds = (cfg.contextIds || [1,2,3,4,5,6,7,8]);
  for (const c of tryIds) {
    const m = await evaluate(PROBE, c);
    const v = m && m.result && m.result.result && m.result.result.value;
    console.log('PROBE ctx', c, '=>', String(v).slice(0, 260));
    try { const o = JSON.parse(v); if (o.ok && o.wxt === 'object') { appCtx = c; } } catch(e) {}
  }
  console.log('APPCTX =', appCtx);
  if (!appCtx) { console.log('NO APP CONTEXT'); process.exit(2); }
  for (const act of cfg.actions || []) {
    if (act.sleep) { await new Promise(r => setTimeout(r, act.sleep)); continue; }
    if (act.eval) {
      const m = await evaluate(act.eval, appCtx);
      const rr = m && m.result && m.result.result;
      console.log('EVAL', act.name || '', '=>', JSON.stringify(rr && rr.value !== undefined ? rr.value : rr).slice(0, 1500));
    }
  }
  console.log('DONE');
  await new Promise(r => setTimeout(r, cfg.keepAlive || 500));
  process.exit(0);
}
main().catch(e => { console.log('FATAL', e.message); process.exit(1); });
