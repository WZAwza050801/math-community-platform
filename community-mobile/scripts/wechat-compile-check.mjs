// Compile an already-open synthetic demo only; never opens or restarts the IDE.
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

function demoOrigin(port) {
  assert.ok(port === 8995 || port === 8996 || port === 8998 || port === 8999, '只支持已登记的 8995、8996、8998 或 8999 合成演示');
  return `http://127.0.0.1:${port}`;
}

export function parseCompileArgs(args) {
  assert.ok(args.length === 1 || args.length === 3, '请使用 --compile [--demo-port 8995|8996|8998|8999]');
  assert.equal(args[0], '--compile', '使用 --compile 才会重载模拟器，请先保存未提交的内容');
  if (args.length === 1) return 8998;
  assert.equal(args[1], '--demo-port', '请使用 --compile [--demo-port 8995|8996|8998|8999]');
  assert.ok(args[2] === '8995' || args[2] === '8996' || args[2] === '8998' || args[2] === '8999', '只支持已登记的 8995、8996、8998 或 8999 合成演示');
  return Number(args[2]);
}

export function assertSafeState(state, demoPort = 8998) {
  assert.deepEqual(state?.routes, ['pages/news/index'], '请先返回新闻首页，避免覆盖页面中的输入');
  assert.ok(Array.isArray(state.keys) && state.keys.every(k => k === 'community.devPort'), '存在社区账号或草稿，停止编译');
  assert.equal(state.origin, demoOrigin(demoPort), '演示连接不是指定的本机演示');
  assert.equal(state.appId, 'touristappid', '仅支持游客项目');
  assert.equal(state.envVersion, 'develop', '仅支持开发版');
}

export function findProjectTargets(targets, project) {
  const normalized = path.resolve(project).toLowerCase();
  const ideMatches = targets.filter(t => {
    if (t.type !== 'page') return false;
    try {
      const candidate = new URL(t.url).searchParams.get('projectpath');
      return candidate && path.resolve(candidate).toLowerCase() === normalized;
    } catch { return false; }
  });
  assert.equal(ideMatches.length, 1, '目标项目未打开或存在多个匹配窗口');
  const ide = ideMatches[0];
  const services = targets.filter(t => t.parentId === ide.id && t.url.includes('/appservice/mainframe'));
  assert.equal(services.length, 1, '目标项目的运行进程缺失或不唯一');
  return { ide, service: services[0] };
}

export async function waitForReplacement(readService, oldId, options = {}) {
  const clock = options.clock ?? Date.now;
  const sleep = options.sleep ?? (ms => new Promise(resolve => setTimeout(resolve, ms)));
  const deadline = clock() + (options.timeout ?? 30000);
  while (clock() < deadline) {
    const candidate = await readService();
    if (candidate?.id && candidate.id !== oldId) return candidate;
    await sleep(300);
  }
  throw new Error('未观察到运行进程替换；编译结果不确定，请在开发者工具中核对');
}

export async function waitForNews(readState, options = {}) {
  const clock = options.clock ?? Date.now;
  const sleep = options.sleep ?? (ms => new Promise(resolve => setTimeout(resolve, ms)));
  const expectedOrigin = demoOrigin(options.demoPort ?? 8998);
  const deadline = clock() + (options.timeout ?? 15000);
  while (clock() < deadline) {
    try {
      const state = await readState();
      if (state?.route === 'pages/news/index' && state.news === 2 && state.origin === expectedOrigin) return state;
    } catch { /* The new application context may not have initialized yet. */ }
    await sleep(300);
  }
  throw new Error('重新加载后未读取到预期新闻与演示连接，请检查运行日志');
}

export function logStatus(entries) {
  const errorCount = entries.filter(entry => entry.level === 'error').length;
  return { errorCount, exitCode: errorCount ? 2 : 0 };
}

async function connect(target, port, onEvent = () => {}) {
  const endpoint = new URL(target.webSocketDebuggerUrl);
  assert.equal(endpoint.protocol, 'ws:');
  assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(endpoint.hostname));
  assert.equal(Number(endpoint.port), port, '调试连接不在指定本机端口');
  const socket = new WebSocket(endpoint);
  const pending = new Map();
  let nextId = 0;
  socket.onmessage = event => {
    const msg = JSON.parse(event.data);
    if (!msg.id) { onEvent(msg); return; }
    const item = pending.get(msg.id);
    if (!item) return;
    pending.delete(msg.id);
    clearTimeout(item.timer);
    if (msg.error) item.reject(new Error(JSON.stringify(msg.error)));
    else item.resolve(msg.result);
  };
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => { socket.close(); reject(new Error('调试连接超时')); }, 5000);
    socket.onopen = () => { clearTimeout(timer); resolve(); };
    socket.onerror = () => { clearTimeout(timer); reject(new Error('调试连接失败')); };
  });
  return {
    send(method, params = {}) {
      return new Promise((resolve, reject) => {
        const id = ++nextId;
        const timer = setTimeout(() => { pending.delete(id); reject(new Error(`${method} 超时，操作可能已执行`)); }, 8000);
        pending.set(id, { resolve, reject, timer });
        socket.send(JSON.stringify({ id, method, params }));
      });
    },
    close() { socket.close(); },
  };
}

async function evaluate(connection, expression) {
  const result = await connection.send('Runtime.evaluate', { expression, returnByValue: true });
  if (result.exceptionDetails) throw new Error(`运行状态读取失败：${result.exceptionDetails.text}`);
  return result.result.value;
}

const stateExpression = `(()=>{const app=getApp();const a=wx.getAccountInfoSync().miniProgram;return {
  routes:getCurrentPages().map(p=>p.route),keys:wx.getStorageInfoSync().keys.filter(k=>k.startsWith('community.')),
  origin:app.globalData.apiBase,appId:a.appId,envVersion:a.envVersion}})()`;

async function run() {
  const demoPort = parseCompileArgs(process.argv.slice(2));
  const port = Number(process.env.WECHAT_CDP_PORT || 19222);
  assert.ok(Number.isInteger(port) && port > 0 && port <= 65535, '无效的 WECHAT_CDP_PORT');
  const project = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../miniprogram');
  const readTargets = async () => {
    const response = await fetch(`http://127.0.0.1:${port}/json`, { signal: AbortSignal.timeout(5000) });
    assert.ok(response.ok, '微信开发者工具调试端口不可用');
    return response.json();
  };
  const initial = findProjectTargets(await readTargets(), project);
  const app = await connect(initial.service, port);
  try { assertSafeState(await evaluate(app, stateExpression), demoPort); } finally { app.close(); }
  const ide = await connect(initial.ide, port);
  try {
    const button = await evaluate(ide, `(()=>{const a=[...document.querySelectorAll('.simulator-actionbar-icon-item[title="编译"]')];
      if(a.length!==1)return null;const r=a[0].getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,w:r.width,h:r.height}})()`);
    assert.ok(button?.w > 0 && button?.h > 0, '未找到唯一可见的编译按钮');
    const again = findProjectTargets(await readTargets(), project);
    assert.equal(again.service.id, initial.service.id, '运行状态已改变，请重新检查');
    const current = await connect(again.service, port);
    try { assertSafeState(await evaluate(current, stateExpression), demoPort); } finally { current.close(); }
    await ide.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: button.x, y: button.y, button: 'left', clickCount: 1 });
    await ide.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: button.x, y: button.y, button: 'left', clickCount: 1 });
  } finally { ide.close(); }
  const fresh = await waitForReplacement(async () => {
    const targets = await readTargets();
    const sameIde = targets.find(t => t.id === initial.ide.id);
    assert.ok(sameIde, '原项目窗口已关闭，停止检查');
    const services = targets.filter(t => t.parentId === sameIde.id && t.url.includes('/appservice/mainframe'));
    assert.ok(services.length <= 1, '出现多个运行进程，检查结果不确定');
    return services[0];
  }, initial.service.id);
  const entries = [];
  const record = message => {
    if (message.method === 'Runtime.exceptionThrown') {
      const detail = message.params?.exceptionDetails;
      entries.push({ level: 'error', message: String(detail?.exception?.description || detail?.text || '异常').slice(0, 500) });
    } else if (message.method === 'Log.entryAdded' && ['error', 'warning'].includes(message.params?.entry?.level)) {
      const entry = message.params.entry;
      entries.push({ level: entry.level, message: String(entry.text || '').slice(0, 500), source: String(entry.url || '').slice(0, 300) });
    } else if (message.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(message.params?.type)) {
      entries.push({ level: message.params.type, message: message.params.args.map(a => String(a.value ?? a.description ?? '')).join(' ').slice(0, 500) });
    }
  };
  const reloaded = await connect(fresh, port, record);
  try {
    await reloaded.send('Runtime.enable');
    await reloaded.send('Log.enable');
    const state = await waitForNews(() => evaluate(reloaded, `(()=>{const pages=typeof getCurrentPages==='function'?getCurrentPages():[];
      const app=typeof getApp==='function'?getApp():null;const p=pages.slice(-1)[0];
      return {route:p?.route,news:p?.data.news?.length,origin:app?.globalData?.apiBase}})()`), { demoPort });
    await new Promise(resolve => setTimeout(resolve, 4000));
    const status = logStatus(entries);
    console.log(JSON.stringify({ compileClicked: true, serviceReplaced: true, news: state.news, origin: state.origin,
      observedErrorCount: status.errorCount, observedLogs: entries.slice(0, 30), logsTruncated: entries.length > 30,
      note: '仅收集重新连接后可见的日志，可能包含历史回放或重复项；不能证明全部页面或真机无错误。' }, null, 2));
    process.exitCode = status.exitCode;
  } finally { reloaded.close(); }
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  run().catch(error => { console.error(`检查未完成：${error.message}`); process.exitCode = 1; });
}
