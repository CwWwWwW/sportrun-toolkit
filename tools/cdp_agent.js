const WS = require('C:/Users/PC/Documents/deepseek-harness/default-workspace/sportrun/work/WMPFDebugger-main/node_modules/ws');
const fs = require('fs');
const url = 'ws://127.0.0.1:62000';
let ws = null;
let id = 1;
const pending = new Map();
const contexts = new Set();
let done = false;
let connectedCount = 0;

function connect() {
  ws = new WS(url);
  ws.on('open', () => {
    connectedCount++;
    console.log('AGENT connected #' + connectedCount);
    contexts.clear();
    send('Runtime.enable', {});
    setTimeout(() => { for (const c of contexts) evaluate(PROBE, c, 'probe'); }, 1500);
  });
  ws.on('message', onMessage);
  ws.on('error', (e) => console.log('AGENT ws error', e.message));
  ws.on('close', () => { console.log('AGENT ws closed, reconnect'); setTimeout(connect, 800); });
}
function send(method, params) { const myId = id++; pending.set(myId, { method }); ws.send(JSON.stringify({ id: myId, method, params: params || {} })); return myId; }
function evaluate(expr, contextId, tag) {
  const myId = id++;
  pending.set(myId, { method: 'Runtime.evaluate', tag, ctx: contextId });
  ws.send(JSON.stringify({ id: myId, method: 'Runtime.evaluate', params: { expression: expr, returnByValue: true, awaitPromise: true, userGesture: true, contextId } }));
  return myId;
}
const PROBE = "(function(){try{var ok=(typeof getApp==='function')&&!!getApp();return JSON.stringify({wxt:typeof wx,app:typeof getApp,ok:ok,gd:(typeof getApp==='function'&&getApp())?Object.keys(getApp().globalData||{}).slice(0,40):null});}catch(e){return 'E:'+e}})()";
const DESC = "(function(){try{var d=Object.getOwnPropertyDescriptor(wx,'getSystemInfoSync');var si=wx.getSystemInfoSync();return JSON.stringify({desc:d?{w:!!d.writable,c:!!d.configurable,type:typeof d.value}:null,si:{platform:si.platform,model:si.model,brand:si.brand,system:si.system,version:si.version,SDKVersion:si.SDKVersion},gdKeys:Object.keys(getApp().globalData||{}).length});}catch(e){return 'E:'+e}})()";
const PATCH = "(function(){try{var a=getApp();if(!a)return 'NO_APP';var gd=a.globalData;gd.platformStatus=0;gd.platform='android';gd.brand='Xiaomi';gd.model='M2012K11AC';wx.reLaunch({url:'/pages/index/index',fail:function(e){console.log('reLaunch fail',JSON.stringify(e))}});return 'PATCHED platformStatus=0 and relaunched';}catch(e){return 'E:'+e+' '+e.stack}})()";
const LOCPATCH = "(function(){try{var out={};out.hasGetLocation=typeof wx.getLocation;out.startLoc=typeof wx.startLocationUpdate;out.onLoc=typeof wx.onLocationChange;out.getSetting=typeof wx.getSetting;var d1=Object.getOwnPropertyDescriptor(wx,'getLocation');out.d1=d1?{w:!!d1.writable,c:!!d1.configurable}:null;return JSON.stringify(out);}catch(e){return 'E:'+e}})()";

function onMessage(data) {
  let m; try { m = JSON.parse(data.toString()); } catch(e) { return; }
  if (m.method === 'Runtime.executionContextCreated') {
    const c = m.params.context;
    contexts.add(c.id);
    console.log('AGENT ctx', c.id, c.origin, 'frame', (c.auxData && c.auxData.frameId) || '', c.name || '');
    setTimeout(() => evaluate(PROBE, c.id, 'probe'), 1200);
    return;
  }
  if (!m.id) return;
  const p = pending.get(m.id); pending.delete(m.id);
  if (!p || !p.tag) return;
  const res = m.result && m.result.result;
  const val = res && res.value !== undefined ? res.value : null;
  if (p.tag === 'probe') {
    console.log('PROBE ctx', p.ctx, '=>', String(val).slice(0, 300));
    try { const obj = JSON.parse(val);
      if (obj && obj.ok && obj.wxt === 'object' && !done) {
        done = true;
        console.log('AGENT FOUND app ctx', p.ctx, 'gdKeys', (obj.gd||[]).length);
        fs.writeFileSync('work/cdp_app_ctx.json', JSON.stringify({ctx: p.ctx, t: Date.now()}));
        evaluate(DESC, p.ctx, 'desc');
        setTimeout(() => evaluate(LOCPATCH, p.ctx, 'locpatch'), 400);
        setTimeout(() => evaluate(PATCH, p.ctx, 'patch'), 1200);
      } } catch(e) {}
  } else if (p.tag === 'desc') { console.log('DESC =>', String(val).slice(0, 1000)); }
  else if (p.tag === 'locpatch') { console.log('LOCPATCH =>', String(val).slice(0, 1000)); }
  else if (p.tag === 'patch') { console.log('PATCH =>', String(val).slice(0, 1500)); }
}
connect();
setInterval(() => {}, 5000);
