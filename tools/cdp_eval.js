const WS = require('C:/Users/PC/Documents/deepseek-harness/default-workspace/sportrun/work/WMPFDebugger-main/node_modules/ws');
const url = 'ws://127.0.0.1:62000';
const expr = process.argv[2] || '1+1';
const ws = new WS(url);
let id = 1;
const targetId = process.argv[3] ? Number(process.argv[3]) : null;
ws.on('open', () => {
  console.log('connected');
  ws.send(JSON.stringify({ id: id++, method: 'Runtime.enable', params: {} }));
  setTimeout(() => {
    const params = { expression: expr, returnByValue: true, awaitPromise: true };
    if (targetId) params.contextId = targetId;
    const myId = id++;
    ws.send(JSON.stringify({ id: myId, method: 'Runtime.evaluate', params }));
    console.log('>> eval id', myId, 'ctx', targetId);
  }, 800);
  setTimeout(() => { ws.close(); process.exit(0); }, 5000);
});
ws.on('message', (data) => {
  const s = data.toString();
  try {
    const m = JSON.parse(s);
    if (m.id) console.log('<< RESP', JSON.stringify(m).slice(0, 4000));
    else if (m.method === 'Runtime.executionContextCreated') console.log('<< CTX', JSON.stringify(m.params.context).slice(0, 500));
    else if (m.method === 'Runtime.consoleAPICalled') console.log('<< CONSOLE', JSON.stringify(m.params.args).slice(0, 300));
  } catch(e) { console.log('<<', s.slice(0,500)); }
});
ws.on('error', (e) => { console.log('ERR', e.message); process.exit(1); });
