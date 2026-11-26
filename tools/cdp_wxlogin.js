const WS = require('C:/Users/PC/Documents/deepseek-harness/default-workspace/sportrun/work/WMPFDebugger-main/node_modules/ws');
const url = 'ws://127.0.0.1:62000';
const ws = new WS(url);
let id = 1;
const pending = new Map();
let appCtx = null;

function call(method, params) {
  const myId = id++;
  return new Promise((resolve) => {
    const timer = setTimeout(() => { pending.delete(myId); resolve(null); }, 8000);
    pending.set(myId, { resolve, timer });
    ws.send(JSON.stringify({ id: myId, method, params: params || {} }));
  });
}
function evaluate(expr, ctx) {
  return call('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true, contextId: ctx });
}
const PROBE = "(function(){try{return JSON.stringify({ok:(typeof getApp==='function')&&!!getApp()});}catch(e){return 'E'}})()";
const LOGIN = "(async function(){try{var r=await new Promise(function(resolve){wx.login({success:function(x){resolve('CODE:'+x.code)},fail:function(e){resolve('ERR:'+JSON.stringify(e))}});});return r;}catch(e){return 'ERR:'+e;}})()";

async function main() {
  await new Promise((res, rej) => { ws.on('open', res); ws.on('error', rej); });
  ws.on('message', (data) => {
    let m; try { m = JSON.parse(data.toString()); } catch (e) { return; }
    if (m.id && pending.has(m.id)) { const p = pending.get(m.id); clearTimeout(p.timer); pending.delete(m.id); p.resolve(m); }
  });
  await call('Runtime.enable', {});
  await new Promise(r => setTimeout(r, 500));
  for (let c = 1; c <= 12; c++) {
    const m = await evaluate(PROBE, c);
    const v = m && m.result && m.result.result && m.result.result.value;
    if (v && v.indexOf('"ok":true') >= 0) { appCtx = c; break; }
  }
  if (!appCtx) { console.log(JSON.stringify({ error: 'no appservice context' })); process.exit(2); }
  console.error('app ctx =', appCtx);
  const m = await evaluate(LOGIN, appCtx);
  const v = m && m.result && m.result.result && m.result.result.value;
  console.log(JSON.stringify({ result: v }));
  const s = String(v || '');
  if (s.indexOf('CODE:') === 0) { console.log(JSON.stringify({ code: s.slice(5) })); process.exit(0); }
  console.log(JSON.stringify({ error: s || 'empty login result' }));
  process.exit(1);
}
main().catch(e => { console.log(JSON.stringify({ error: String(e) })); process.exit(1); });
