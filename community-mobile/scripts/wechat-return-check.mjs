// Verify a prepared, read-only local demo; never opens or focuses the IDE.
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { findProjectTargets } from './wechat-compile-check.mjs';

export function parseArgs(args) {
  assert.ok(args.length === 1 || args.length === 3, '请使用 --check [--demo-port 8998|8999]');
  assert.equal(args[0], '--check', '使用 --check 才会点击模拟器返回按钮');
  if (args.length === 1) return 8999;
  assert.equal(args[1], '--demo-port');
  assert.ok(args[2] === '8998' || args[2] === '8999', '只支持已登记的本机合成演示');
  return Number(args[2]);
}

export function assertReady(state, port, visibility) {
  assert.equal(visibility, 'visible', '请先将微信开发者工具窗口放到前台，再检查返回');
  assert.deepEqual(state?.routes, ['pages/community/index', 'pages/community/detail', 'pages/discussion/detail'], '请先从专题进入一条讨论');
  assert.ok(Array.isArray(state.keys) && state.keys.every(key => key === 'community.devPort'), '存在社区账号或草稿，停止检查');
  assert.equal(state.origin, `http://127.0.0.1:${port}`, '不是指定的本机演示');
  assert.equal(state.appId, 'touristappid', '仅支持游客项目');
  assert.equal(state.envVersion, 'develop', '仅支持开发版');
  assert.ok(Number.isSafeInteger(state.topicId) && state.topicId > 0 && state.postNumber === 1, '讨论目标不完整');
  assert.equal(state.slug, 'number-theory', '仅检查数论专题');
  assert.ok(['activity', 'new'].includes(state.sort), '专题排序无效');
  assert.ok(state.position && Number.isSafeInteger(state.position.id) && state.position.id > 0, '没有已记录的返回位置');
  assert.equal(state.position.slug, state.slug);
  assert.equal(state.position.sort, state.sort);
  assert.equal(state.position.server, state.origin);
  assert.equal(state.position.fixture, false);
  assert.ok(Number.isSafeInteger(state.position.pages) && state.position.pages > 0);
}

export function returned(page, position, visible) {
  return JSON.stringify(page?.routes) === JSON.stringify(['pages/community/index', 'pages/community/detail']) &&
    page.state === 'ok' && page.position == null && page.slug === position.slug && page.sort === position.sort &&
    page.origin === position.server && page.fixture === false &&
    Array.isArray(page.ids) && page.ids.includes(position.id) && visible === true;
}

async function connect(target, port) {
  const endpoint = new URL(target.webSocketDebuggerUrl);
  assert.equal(endpoint.protocol, 'ws:');
  assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(endpoint.hostname));
  assert.equal(Number(endpoint.port), port, '调试连接不是本机指定端口');
  const socket = new WebSocket(endpoint);
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => { socket.close(); reject(new Error('调试连接超时')); }, 5000);
    socket.onopen = () => { clearTimeout(timer); resolve(); };
    socket.onerror = () => { clearTimeout(timer); reject(new Error('调试连接失败')); };
  });
  let id = 0;
  const pending = new Map();
  socket.onmessage = event => {
    const msg = JSON.parse(event.data);
    const item = pending.get(msg.id);
    if (!item) return;
    pending.delete(msg.id);
    clearTimeout(item.timer);
    if (msg.error) item.reject(new Error(msg.error.message)); else item.resolve(msg.result);
  };
  return {
    send(method, params = {}) {
      return new Promise((resolve, reject) => {
        const current = ++id;
        const timer = setTimeout(() => { pending.delete(current); reject(new Error(`${method} 超时`)); }, 8000);
        pending.set(current, { resolve, reject, timer });
        socket.send(JSON.stringify({ id: current, method, params }));
      });
    },
    close() { socket.close(); },
  };
}

async function evaluate(connection, expression) {
  const result = await connection.send('Runtime.evaluate', { expression, returnByValue: true });
  if (result.exceptionDetails) throw new Error('读取模拟器状态失败');
  return result.result.value;
}

const readyExpression = `(()=>{const pages=getCurrentPages(),app=getApp(),a=wx.getAccountInfoSync().miniProgram;
  const parent=pages[1],current=pages.at(-1);return {routes:pages.map(p=>p.route),
  keys:wx.getStorageInfoSync().keys.filter(k=>k.startsWith('community.')),origin:app.globalData.apiBase,
  appId:a.appId,envVersion:a.envVersion,topicId:current?.topicId,postNumber:current?.postNumber,
  slug:parent?.slug,sort:parent?.data.sort,position:parent?.returnPosition}})()`;

async function run() {
  const demoPort = parseArgs(process.argv.slice(2));
  const port = Number(process.env.WECHAT_CDP_PORT || 19222);
  assert.ok(Number.isInteger(port) && port > 0 && port <= 65535, '无效的调试端口');
  const project = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../miniprogram');
  const targets = async () => {
    const response = await fetch(`http://127.0.0.1:${port}/json`, { signal: AbortSignal.timeout(5000) });
    assert.ok(response.ok, '微信开发者工具调试端口不可用');
    return response.json();
  };
  const initial = findProjectTargets(await targets(), project);
  const ide = await connect(initial.ide, port);
  let app;
  try {
    app = await connect(initial.service, port);
    const visibility = await evaluate(ide, 'document.visibilityState');
    const state = await evaluate(app, readyExpression);
    assertReady(state, demoPort, visibility);
    const button = await evaluate(ide, `(()=>{const nav=Array.from(document.querySelectorAll('.simulator .navigator'))
      .find(e=>getComputedStyle(e).visibility==='visible'&&e.querySelector('.navigator-title')?.textContent==='讨论');
      const a=nav?.querySelector('.simulator-navigate-left');if(!a||getComputedStyle(a).visibility!=='visible')return null;
      const r=a.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,w:r.width,h:r.height}})()`);
    assert.ok(button?.w > 0 && button?.h > 0, '模拟器返回按钮不可用');
    const fresh = findProjectTargets(await targets(), project);
    assert.equal(fresh.service.id, initial.service.id, '运行进程已变化，停止检查');
    const again = await evaluate(app, readyExpression);
    assertReady(again, demoPort, await evaluate(ide, 'document.visibilityState'));
    assert.deepEqual(again, state, '页面状态已变化，停止检查');
    await ide.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: button.x, y: button.y, button: 'left', clickCount: 1 });
    await ide.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: button.x, y: button.y, button: 'left', clickCount: 1 });
    const deadline = Date.now() + 15000;
    while (Date.now() < deadline) {
      const list = await targets();
      const current = findProjectTargets(list, project);
      assert.equal(current.service.id, initial.service.id, '返回后运行进程变化，结果不确定');
      const page = await evaluate(app, `(()=>{const ps=getCurrentPages(),p=ps.at(-1);return {routes:ps.map(x=>x.route),
        state:p.data.state,position:p.returnPosition,slug:p.slug,sort:p.data.sort,
        origin:getApp().globalData.apiBase,fixture:Boolean(getApp().globalData.useFixture),
        ids:[...(p.data.pinned||[]),...(p.data.items||[])].map(x=>x.id)}})()`);
      const frame = list.find(t => t.parentId === initial.ide.id && t.url.includes('/__pageframe__/pages/community/detail'));
      if (frame && page.routes.at(-1) === 'pages/community/detail') {
        const view = await connect(frame, port);
        let visible;
        try {
          visible = await evaluate(view, `(()=>{const e=document.getElementById('community-topic-${state.position.id}');
            if(!e)return false;const r=e.getBoundingClientRect();return r.bottom>0&&r.top<innerHeight})()`);
        } finally { view.close(); }
        if (returned(page, state.position, visible)) {
          console.log(JSON.stringify({ ok: true, topicId: state.topicId, anchorId: state.position.id,
            slug: state.position.slug, sort: state.position.sort, origin: state.origin,
            note: '仅验证本机游客演示的返回与可见位置；编译日志及真机仍需单独检查。' }, null, 2));
          return;
        }
      }
      await new Promise(resolve => setTimeout(resolve, 200));
    }
    throw new Error('未观察到已核验的原位置，请检查开发者工具显示与日志');
  } finally { app?.close(); ide.close(); }
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  run().catch(error => { console.error(`检查未完成：${error.message}`); process.exitCode = 1; });
}
