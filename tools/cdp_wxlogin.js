// 通过 WMPFDebugger CDP 代理执行 wx.login 取 code（优先调试器自带 ws，回退 Node 内置 WebSocket）
const path = require('path');
const ROOT = path.resolve(__dirname, '..');

function requireWs() {
  const candidates = [
    process.env.SPORTRUN_WS_PATH,
    path.join(ROOT, 'work', 'WMPFDebugger-main', 'node_modules', 'ws'),
    path.join(process.cwd(), 'work', 'WMPFDebugger-main', 'node_modules', 'ws'),
    path.join(process.cwd(), 'node_modules', 'ws'),
    'ws',
  ].filter(Boolean);
  for (const cand of candidates) {
    try { return require(cand); } catch (e) {}
  }
  return null;
}

function makeSocket(url) {
  const W = requireWs();
  if (W) return new W(url);
  if (typeof WebSocket !== 'undefined') return new WebSocket(url);
  throw new Error('WebSocket 不可用（需要 WMPFDebugger 的 ws 或 Node 22+）');
}

const url = 'ws://127.0.0.1:62000';
let id = 1;
const pending = new Map();
let gotAny = false;
let ws = null;

function call(method, params, timeoutMs) {
  const myId = id++;
  return new Promise((resolve) => {
    const timer = setTimeout(() => { pending.delete(myId); resolve(null); }, timeoutMs || 2500);
    pending.set(myId, { resolve, timer });
    try { ws.send(JSON.stringify({ id: myId, method, params: params || {} })); }
    catch (e) { clearTimeout(timer); pending.delete(myId); resolve(null); }
  });
}
function evaluate(expr, ctx, timeoutMs) {
  const params = { expression: expr, returnByValue: true, awaitPromise: true };
  if (ctx) params.contextId = ctx;
  return call('Runtime.evaluate', params, timeoutMs);
}
const PROBE = "(function(){try{return JSON.stringify({ok:(typeof getApp==='function')&&!!getApp()});}catch(e){return 'E'}})()";
const LOGIN = "(async function(){try{var r=await new Promise(function(resolve){wx.login({success:function(x){resolve('CODE:'+x.code)},fail:function(e){resolve('ERR:'+JSON.stringify(e))}});});return r;}catch(e){return 'ERR:'+e;}})()";

function finish(obj, code) {
  try { console.log(JSON.stringify(obj)); } catch (e) {}
  process.exit(code);
}

function handleMessage(data) {
  gotAny = true;
  let text = null;
  if (typeof data === 'string') text = data;
  else if (Buffer.isBuffer(data)) text = data.toString('utf8');
  else if (data instanceof ArrayBuffer) text = Buffer.from(data).toString('utf8');
  if (text === null) return;
  let m; try { m = JSON.parse(text); } catch (e) { return; }
  if (m.id && pending.has(m.id)) {
    const p = pending.get(m.id); clearTimeout(p.timer); pending.delete(m.id); p.resolve(m);
  }
}

async function main() {
  ws = makeSocket(url);
  const fail = (msg) => finish({ error: msg }, 1);
  const timer = setTimeout(() => fail('超时：CDP 无响应（小程序可能未打开）'), 20000);
  const openPromise = new Promise((resolve, reject) => {
    if (ws.addEventListener) {
      ws.addEventListener('open', resolve, { once: true });
      ws.addEventListener('error', reject, { once: true });
    } else {
      ws.on('open', resolve);
      ws.on('error', reject);
    }
  });
  try { await openPromise; } catch (e) { clearTimeout(timer); return fail('无法连接 CDP 62000（WMPFDebugger 未运行）'); }
  if (ws.addEventListener) {
    if ('binaryType' in ws) { try { ws.binaryType = 'arraybuffer'; } catch (e) {} }
    ws.addEventListener('message', (ev) => {
      const d = ev.data;
      if (typeof d === 'string') return handleMessage(d);
      if (d instanceof ArrayBuffer) return handleMessage(Buffer.from(d).toString('utf8'));
      if (d && typeof d.arrayBuffer === 'function') { d.arrayBuffer().then(buf => handleMessage(Buffer.from(buf))); return; }
      return handleMessage(d);
    });
  } else {
    ws.on('message', handleMessage);
  }

  await call('Runtime.enable', {}, 4000);
  let ctx = 0;
  let value = null;
  for (let c = 0; c <= 12; c++) {
    const m = await evaluate(PROBE, c || undefined, 1500);
    const v = m && m.result && m.result.result && m.result.result.value;
    if (v && String(v).indexOf('"ok":true') >= 0) { ctx = c; value = v; break; }
    if (!gotAny && c >= 2) break;
  }
  if (!value) { clearTimeout(timer); return fail('找不到 appservice 上下文：请先在微信里打开 SportRun 小程序'); }
  const m2 = await evaluate(LOGIN, ctx || undefined, 8000);
  const v2 = m2 && m2.result && m2.result.result && m2.result.result.value;
  const s = String(v2 || '');
  clearTimeout(timer);
  if (s.indexOf('CODE:') === 0) return finish({ code: s.slice(5) }, 0);
  fail(s || 'wx.login 无返回');
}
main().catch(e => finish({ error: String(e) }, 1));
