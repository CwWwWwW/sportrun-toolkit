const path = require('path');
const WS = require('C:/Users/PC/Documents/deepseek-harness/default-workspace/sportrun/work/WMPFDebugger-main/node_modules/ws');

const url = process.env.CDP_URL || 'ws://127.0.0.1:62000';
const expr = process.argv[2] || '1+1';
const ws = new WS(url);
let id = 1;
const pending = new Map();

function send(method, params) {
  const myId = id++;
  ws.send(JSON.stringify({ id: myId, method, params: params || {} }));
  console.log('>>', myId, method, JSON.stringify(params || {}).slice(0, 300));
  return myId;
}

ws.on('open', () => {
  console.log('connected', url);
  send('Runtime.enable', {});
  setTimeout(() => send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true }), 500);
  setTimeout(() => { console.log('done'); ws.close(); process.exit(0); }, 6000);
});
ws.on('message', (data) => {
  const s = data.toString();
  console.log('<<', s.slice(0, 3000));
});
ws.on('error', (e) => { console.log('ERR', e.message); process.exit(1); });
ws.on('close', () => console.log('closed'));
