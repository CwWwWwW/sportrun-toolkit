const WS = require('C:/Users/PC/Documents/deepseek-harness/default-workspace/sportrun/work/WMPFDebugger-main/node_modules/ws');
const url = 'ws://127.0.0.1:62000';
const probe = "(function(){try{return JSON.stringify({wxt:typeof wx,getApp:typeof getApp,Page:typeof Page,Component:typeof Component,appData:(typeof getApp==='function'&&getApp())?Object.keys(getApp().globalData||{}).slice(0,30):null});}catch(e){return 'E:'+e}})()";
const ws = new WS(url);
let id = 1;
const ctxIds = [];
let phase = 0;
const pending = new Map();
function send(method, params) { const myId = id++; ws.send(JSON.stringify({id: myId, method, params: params||{}})); pending.set(myId, method); return myId; }
ws.on('open', () => {
  console.log('connected');
  send('Runtime.enable', {});
  setTimeout(() => { phase = 1; for (const c of ctxIds) { setTimeout(()=>send('Runtime.evaluate', {expression: probe, returnByValue: true, contextId: c, awaitPromise: true, userGesture: true}), 50); } }, 1200);
  setTimeout(() => { ws.close(); process.exit(0); }, 5000);
});
ws.on('message', (data) => {
  const m = JSON.parse(data.toString());
  if (m.method === 'Runtime.executionContextCreated') { ctxIds.push(m.params.context.id); console.log('CTX', m.params.context.id, m.params.context.origin, m.params.context.auxData && m.params.context.auxData.frameId, m.params.context.name || ''); }
  else if (m.id) {
    if (m.result && m.result.result) console.log('RESP id', m.id, '=>', JSON.stringify(m.result.result.value !== undefined ? m.result.result.value : m.result.result).slice(0, 1200));
    else console.log('RESP id', m.id, JSON.stringify(m).slice(0,600));
  }
});
ws.on('error', (e) => { console.log('ERR', e.message); process.exit(1); });
