// Read-only layout check for the running synthetic discussion in WeChat DevTools.
// Open topic 102, floor 3 in the project before running this script.
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const port = Number(process.env.WECHAT_CDP_PORT || 19222);
assert(Number.isInteger(port) && port > 0 && port <= 65535, 'invalid WECHAT_CDP_PORT');
const project = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../miniprogram').toLowerCase();
const response = await fetch(`http://127.0.0.1:${port}/json`, { signal: AbortSignal.timeout(5000) });
assert(response.ok, 'WeChat CDP endpoint unavailable');
const targets = await response.json();
const ide = targets.find((target) => {
  if (target.type !== 'page') return false;
  try {
    const candidate = new URL(target.url).searchParams.get('projectpath');
    return candidate && path.resolve(candidate).toLowerCase() === project;
  } catch { return false; }
});
assert(ide, 'the CDP port is not displaying this mini-program project');
const child = (part) => targets.find((target) => target.parentId === ide.id && target.url.includes(part));
const service = child('/appservice/mainframe');
const frame = child('/__pageframe__/pages/discussion/detail');
assert(service && frame, 'open discussion 102, floor 3 in the simulator first');

async function evaluate(target, expression) {
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  return await new Promise((resolve, reject) => {
    const timer = setTimeout(() => { ws.close(); reject(new Error('CDP response timed out')); }, 5000);
    ws.onerror = () => { clearTimeout(timer); reject(new Error('CDP connection failed')); };
    ws.onopen = () => ws.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression, returnByValue: true } }));
    ws.onmessage = (event) => {
      const message = JSON.parse(event.data);
      if (message.id !== 1) return;
      clearTimeout(timer); ws.close();
      if (message.error || message.result?.exceptionDetails) reject(new Error('CDP expression failed'));
      else resolve(message.result.result.value);
    };
  });
}

const current = await evaluate(service, `(()=>{const pages=getCurrentPages();const p=pages[pages.length-1];return {route:p?.route,options:p?.options}})()`);
assert.equal(current.route, 'pages/discussion/detail');
assert.equal(String(current.options.topicId), '102');
assert.equal(String(current.options.postNumber), '3');
const layout = await evaluate(frame, `(()=>{
  const floor=document.querySelector('#post-3');
  const body=floor?.querySelector('.body');
  const formula=floor?.querySelector('.formula-scroll');
  const math=formula?.querySelector('.katex-display');
  if(!floor || !body || !formula || !math) return null;
  const f=floor.getBoundingClientRect(), b=body.getBoundingClientRect();
  const box=formula.getBoundingClientRect(), m=math.getBoundingClientRect();
  return {floorWidth:f.width,bodyWidth:b.width,formulaTop:box.top,formulaBottom:box.bottom,mathTop:m.top,mathBottom:m.bottom,hasActions:!!body.querySelector('.floor-actions')};
})()`);
assert(layout, 'synthetic third floor or its rendered formula was not found');
assert(layout.bodyWidth >= layout.floorWidth * 0.5, 'floor text is compressed by adjacent controls');
assert(layout.hasActions, 'floor actions are not inside the content area');
assert(layout.mathTop >= layout.formulaTop - 1 && layout.mathBottom <= layout.formulaBottom + 1, 'rendered formula is vertically clipped');
console.log(JSON.stringify({ ok: true, topicId: 102, postNumber: 3, ...layout }));
