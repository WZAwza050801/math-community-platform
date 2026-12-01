// Isolated synthetic news-submission acceptance in an already open WeChat project.
// Requires an empty community session and the default local preview; never uploads.
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

assert.equal(process.env.COMMUNITY_L114_ISOLATED, '1', 'start a fresh isolated test server and explicitly set COMMUNITY_L114_ISOLATED=1');
const origin = 'http://127.0.0.1:18954';
const port = 19222;
const expectedProject = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../miniprogram').toLowerCase();
const getTargets = async () => (await fetch(`http://127.0.0.1:${port}/json`)).json();
let targets = await getTargets();
const ide = targets.find((t) => {
  if (t.type !== 'page') return false;
  try { const p = new URL(t.url).searchParams.get('projectpath'); return p && path.resolve(p).toLowerCase() === expectedProject; }
  catch { return false; }
});
assert(ide, 'WeChat must already have this project open');
const service = targets.find((t) => t.parentId === ide.id && t.url.includes('/appservice/mainframe'));
assert(service, 'WeChat app service is not available');
async function evaluate(target, expression, timeoutMs = 12000) {
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  return await new Promise((resolve, reject) => {
    const timer = setTimeout(() => { ws.close(); reject(new Error('CDP evaluation timed out')); }, timeoutMs);
    ws.onerror = () => { clearTimeout(timer); reject(new Error('CDP connection failed')); };
    ws.onopen = () => ws.send(JSON.stringify({id:1, method:'Runtime.evaluate', params:{expression, returnByValue:true, awaitPromise:true}}));
    ws.onmessage = (event) => { const m = JSON.parse(event.data); if (m.id !== 1) return;
      clearTimeout(timer); ws.close();
      if (m.error || m.result?.exceptionDetails) reject(new Error('CDP evaluation failed: ' + JSON.stringify(m.result?.exceptionDetails?.text || m.error)));
      else resolve(m.result.result.value);
    };
  });
}
const readState = () => evaluate(service, `(()=>({route:getCurrentPages().slice(-1)[0]?.route,origin:getApp().globalData.apiBase,keys:wx.getStorageInfoSync().keys.filter(k=>k.startsWith('community.'))}))()`);
const before = await readState();
assert(['pages/news/index', 'pages/news/submit'].includes(before.route), 'leave the simulator on the news home or submission page');
assert.equal(before.origin, 'http://127.0.0.1:8000', 'unexpected preview origin');
assert.equal(before.keys.length, 0, 'existing community data must not be overwritten');
const health = await fetch(`${origin}/health/live`);
assert(health.ok, 'start the isolated L114 test server first');
const login = await fetch(`${origin}/api/v1/auth/login`, { method:'POST', headers:{'content-type':'application/json'},
  body:JSON.stringify({email:'lin.an@campus.example',password:'fixture-password'}) });
assert(login.ok, 'synthetic test login failed');
const auth = await login.json();
assert.equal(auth.user.forumUserId, 'user-a');
const nonce = randomUUID();
const initial = {title:'隔离原稿',summary:'合成摘要',body:'原始正文',sourceName:'合成来源',
  sourceUrl:`https://example.test/l114-source-${nonce}`,intentId:`news-l114-original-${nonce}`};
const duplicateIntent = `news-l114-duplicate-${nonce}`;
const newSource = `https://example.test/l114-new-source-${nonce}`;
const send = (payload) => fetch(`${origin}/api/v1/news/submissions`,{method:'POST',
  headers:{'content-type':'application/json',authorization:`Bearer ${auth.token}`},body:JSON.stringify(payload)});
const first = await send(initial); assert(first.ok, 'cannot create isolated original');
const firstBody = await first.json(); assert.equal(firstBody.duplicate, false);
const session = {token:auth.token, user:auth.user, generation:1, server:origin, drafts:{news:{...initial,body:'当前待保留正文',submissionPending:false}}};
let mutated = false;
try {
  mutated = true; // Cleanup also handles a timeout after the evaluation reached the IDE.
  const started = await evaluate(service, `(()=>{const app=getApp();const keys=wx.getStorageInfoSync().keys.filter(k=>k.startsWith('community.'));
    const current=getCurrentPages().slice(-1)[0];
    if(keys.length||app.globalData.apiBase!=='http://127.0.0.1:8000'||!['pages/news/index','pages/news/submit'].includes(current?.route))return false;
    app.globalData.apiBase=${JSON.stringify(origin)};wx.setStorageSync('community.session',${JSON.stringify(JSON.stringify(session))});
    if(current.route==='pages/news/index')wx.navigateTo({url:'/pages/news/submit'});else {current.setData({ok:false,submitting:false});current.onLoad();}return true;})()`);
  assert(started, 'simulator state changed; no state was replaced');
  for(let i=0;i<30;i++) { if((await readState()).route === 'pages/news/submit') break; await new Promise(r=>setTimeout(r,300)); }
  assert.equal((await readState()).route, 'pages/news/submit', 'simulator did not navigate');
  const conflict = await evaluate(service, `(async()=>{const p=getCurrentPages().slice(-1)[0];await p.submit();return {ok:p.data.ok, conflict:p.data.submissionConflict,body:p.data.body,message:p.data.message};})()`);
  assert.equal(conflict.ok,false); assert.equal(conflict.conflict,true); assert.equal(conflict.body,'当前待保留正文');
  const check = await evaluate(service, `(async()=>{const p=getCurrentPages().slice(-1)[0];await p.checkPriorSubmission();return {ok:p.data.ok,message:p.data.message};})()`);
  assert.equal(check.ok,false); assert.match(check.message,/不能证明/);
  // Prepare a separate synthetic request for the same source; its payload differs.
  await evaluate(service, `(()=>{const app=getApp();const s=JSON.parse(wx.getStorageSync('community.session'));
    if(app.globalData.apiBase!==${JSON.stringify(origin)}||s.token!==${JSON.stringify(auth.token)})throw Error('session changed');
    s.drafts.news={...s.drafts.news,intentId:${JSON.stringify(duplicateIntent)},submissionPending:false,submissionConflict:false};
    wx.setStorageSync('community.session',JSON.stringify(s));const p=getCurrentPages().slice(-1)[0];p.onLoad();return true;})()`);
  const duplicate = await evaluate(service, `(async()=>{const p=getCurrentPages().slice(-1)[0];await p.submit();return {ok:p.data.ok,pending:p.data.submissionPending,body:p.data.body,message:p.data.message};})()`);
  assert.equal(duplicate.ok,false);assert.equal(duplicate.pending,false);assert.equal(duplicate.body,'当前待保留正文');assert.match(duplicate.message,/未作为新稿送出/);
  targets = await getTargets();
  const frame = targets.find(t=>t.parentId===ide.id && t.url.includes('/__pageframe__/pages/news/submit'));
  assert(frame, 'news submission frame was not created');
  const rendered = await evaluate(frame, `(()=>({text:document.body.innerText||document.body.textContent}))()`);
  assert.match(rendered.text,/未作为新稿送出/);
  const saved = await evaluate(service, `(async()=>{const p=getCurrentPages().slice(-1)[0];
    p.edit({currentTarget:{dataset:{field:'sourceUrl'}},detail:{value:${JSON.stringify(newSource)}}});
    await p.submit();return {ok:p.data.ok,message:p.data.message};})()`);
  assert.equal(saved.ok,true); assert.match(saved.message,/已提交给编辑/);
  console.log(JSON.stringify({ok:true,conflict:conflict.message,checked:check.message,duplicate:duplicate.message,renderedDuplicate:true,newSubmission:saved.message}));
} finally {
  if (mutated) {
    const cleaned = await evaluate(service, `(()=>{const app=getApp();const keys=wx.getStorageInfoSync().keys.filter(k=>k.startsWith('community.'));
      if(!keys.length && app.globalData.apiBase==='http://127.0.0.1:8000')return true;
      if(!keys.length && app.globalData.apiBase===${JSON.stringify(origin)}){app.globalData.apiBase='http://127.0.0.1:8000';return true;}
      let s;try{s=JSON.parse(wx.getStorageSync('community.session'));}catch{return false;}
      if(keys.some(k=>k!=='community.session')||app.globalData.apiBase!==${JSON.stringify(origin)}||s.token!==${JSON.stringify(auth.token)})return false;
      wx.removeStorageSync('community.session');app.globalData.apiBase='http://127.0.0.1:8000';
      const page=getCurrentPages().slice(-1)[0];if(page?.route==='pages/news/submit')page.syncOwner();return true;})()`);
    if (!cleaned) throw new Error('test session was changed externally; automatic cleanup deliberately stopped');
  }
}
