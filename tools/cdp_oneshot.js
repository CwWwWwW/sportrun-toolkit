const WS = require('C:/Users/PC/Documents/deepseek-harness/default-workspace/sportrun/work/WMPFDebugger-main/node_modules/ws');
const fs = require('fs');
const url = 'ws://127.0.0.1:62000';
const actionsFile = process.argv[2] || 'work/cdp_actions.json';
const actionsConfig = JSON.parse(fs.readFileSync(actionsFile, 'utf8'));
const ws = new WS(url);
let id = 1;
const pending = new Map();
const contexts = [];
let appCtx = null;
let finished = false;

function call(method, params) {
  const myId = id++;
  return new Promise((resolve, reject) => {
    pending.set(myId, { resolve, reject, method });
    ws.send(JSON.stringify({ id: myId, method, params: params || {} }));
  });
}
function evaluate(expr, ctxId) {
  return call('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true, userGesture: true, contextId: ctxId });
}
const PROBE = "(function(){try{var ok=(typeof getApp==='function')&&!!getApp();return JSON.stringify({wxt:typeof wx,app:typeof getApp,ok:ok,gd:(typeof getApp==='function'&&getApp())?Object.keys(getApp().globalData||{}).length:null});}catch(e){return 'E:'+e}})()";

function onMessage(data) {
  let m; try { m = JSON.parse(data.toString()); } catch(e) { return; }
  if (m.method === 'Runtime.executionContextCreated') {
    contexts.push(m.params.context);
    return;
  }
  if (m.method === 'Runtime.consoleAPICalled') {
    const args = (m.params.args || []).map(a => a.value !== undefined ? a.value : (a.description !== undefined ? a.description : a.type));
    console.log('CONSOLE[' + m.params.type + ']', String(args.join(' ')).slice(0, 300));
    return;
  }
  if (m.id) {
    const p = pending.get(m.id); pending.delete(m.id);
    if (p) {
      if (m.error) p.reject(new Error(JSON.stringify(m.error)));
      else p.resolve(m.result);
    }
  }
}

async function main() {
  await new Promise((res, rej) => { ws.on('open', res); ws.on('error', rej); });
  ws.on('message', onMessage);
  console.log('connected, contexts so far:', contexts.length);
  await call('Runtime.enable', {});
  await new Promise(r => setTimeout(r, actionsConfig.waitContexts || 1200));
  console.log('contexts:', contexts.map(c => c.id + '@' + (c.auxData && c.auxData.frameId)).join(','));
  for (const c of contexts) {
    try {
      const r = await evaluate(PROBE, c.id);
      const v = r && r.result && r.result.value;
      console.log('PROBE ctx', c.id, '=>', String(v).slice(0, 260));
      try { const o = JSON.parse(v); if (o.ok && o.wxt === 'object') { appCtx = c.id; } } catch(e) {}
    } catch (e) { console.log('PROBE ctx', c.id, 'ERR', e.message.slice(0, 120)); }
  }
  console.log('APPCTX =', appCtx);
  if (!appCtx) { console.log('NO APP CONTEXT'); process.exit(2); }
  for (const act of actionsConfig.actions || []) {
    if (act.sleep) { await new Promise(r => setTimeout(r, act.sleep)); continue; }
    if (act.eval) {
      try {
        const r = await evaluate(act.eval, appCtx);
        const v = r && r.result;
        console.log('EVAL', act.name || '', '=>', JSON.stringify(v && v.value !== undefined ? v.value : v).slice(0, 1200));
      } catch (e) { console.log('EVAL', act.name || '', 'ERR', e.message.slice(0, 300)); }
    }
  }
  console.log('DONE');
  await new Promise(r => setTimeout(r, actionsConfig.keepAlive || 800));
  process.exit(0);
}
main().catch(e => { console.log('FATAL', e.message); process.exit(1); });
