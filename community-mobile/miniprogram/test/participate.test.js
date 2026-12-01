const assert = require("node:assert/strict");
const { execFileSync, spawn } = require("node:child_process");
const fs = require("node:fs");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");
const {
  appealBody,
  closureBody,
  callApi,
  createSession,
  loginSession,
  proofBody,
  publicUserView,
  questionBody,
  reportBody,
  newsSubmissionBody
} = require("../utils/client");
const demo = require("../fixtures/demo.json");

const webRoot = path.resolve(__dirname, "../../../community-web");
const dbPath = path.join(os.tmpdir(), `community-l9-${process.pid}.sqlite`);
const password = "fixture-password";
let child;
let origin;

test('community return rechecks later pages in the selected sort on an isolated live site', async () => {
  let definition;
  const paths = [], scrolls = [], navigations = [];
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.Page = value => { definition = value; };
  global.wx = { getStorageSync: () => '', navigateTo: options => navigations.push(options.url),
    pageScrollTo: options => scrolls.push(options.selector), request(options) {
      const url = new URL(options.url);
      if (url.pathname === '/api/v1/communities/number-theory') url.searchParams.set('limit', '2');
      paths.push(url.pathname + url.search);
      fetch(url, { method: options.method, headers: options.header })
        .then(async result => options.success({ statusCode: result.status, data: await result.json() }))
        .catch(error => options.fail(error));
    }};
  const modulePath = require.resolve('../pages/community/detail'); delete require.cache[modulePath]; require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data },
    setData(value, done) { Object.assign(this.data, value); if (done) done(); } });
  const initial = page.onLoad({ slug: 'number-theory' }); page.onShow(); await initial;
  await page.setSort({ currentTarget: { dataset: { sort: 'new' } } });
  const firstIds = page.data.items.map(item => item.id);
  assert.ok(page.data.nextCursor);
  await page.loadMore();
  const target = page.data.items.find(item => !firstIds.includes(item.id));
  assert.ok(target);
  page.openTopic({ currentTarget: { dataset: { id: target.id } } });
  assert.equal(navigations[0], `/pages/discussion/detail?topicId=${target.id}&postNumber=1`);
  page.onHide(); await page.onShow();
  assert.equal(page.data.sort, 'new');
  assert.ok(page.data.items.some(item => item.id === target.id));
  assert.deepEqual(scrolls, [`#community-topic-${target.id}`]);
  assert.ok(paths.filter(path => path.includes('sort=new') && path.includes('cursor=')).length >= 2);
  page.onUnload();
});

test('search scope matches the website API and retains scope across pages on an isolated live site', async () => {
  let definition;
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.Page = value => { definition = value; };
  global.wx = { getStorageSync: () => '', request(options) {
    const url = new URL(options.url);
    if (url.pathname === '/api/v1/search') url.searchParams.set('limit', '1');
    fetch(url, { method: options.method, headers: options.header })
      .then(async result => options.success({ statusCode: result.status, data: await result.json() }))
      .catch(error => options.fail(error));
  }};
  const modulePath = require.resolve('../pages/search/index'); delete require.cache[modulePath]; require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data },
    setData(value) { Object.assign(this.data, value); } });
  page.onLoad(); page.onShow(); page.edit({ detail: { value: '数论' } }); await page.submit();
  for (const scope of ['problem', 'news', 'discussion']) {
    await page.setScope({ currentTarget: { dataset: { scope } } });
    const expected = await (await fetch(`${origin}/api/v1/search?q=${encodeURIComponent('数论')}&scope=${scope}&limit=1`)).json();
    assert.equal(page.data.state, 'ok');
    assert.deepEqual(page.data.items.map(item => [item.kind, item.id]), expected.items.map(item => [item.kind, item.id]));
    assert.ok(page.data.items.every(item => item.kind === scope));
    if (expected.nextCursor) {
      const next = await (await fetch(`${origin}/api/v1/search?q=${encodeURIComponent('数论')}&scope=${scope}&limit=1&cursor=${encodeURIComponent(expected.nextCursor)}`)).json();
      await page.loadMore();
      assert.deepEqual(page.data.items.map(item => [item.kind, item.id]), [...expected.items, ...next.items].map(item => [item.kind, item.id]));
    }
  }
  page.onUnload();
});

test('community sort matches the website on an isolated live site', async () => {
  const sql = (code, ...args) => execFileSync('uv', ['run', '--locked', 'python', '-c', code, dbPath, ...args],
    { cwd: webRoot, encoding: 'utf8' });
  const before = sql('import sqlite3,sys,json; c=sqlite3.connect(sys.argv[1]); print(json.dumps(c.execute("SELECT id,published_at,last_public_activity_at FROM topics WHERE id IN (102,103) ORDER BY id").fetchall())); c.close()');
  const update = 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("UPDATE topics SET published_at=?,last_public_activity_at=? WHERE id=?",(sys.argv[3],sys.argv[4],int(sys.argv[2]))); c.commit(); c.close()';
  let definition;
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.Page = value => { definition = value; };
  global.wx = { getStorageSync: () => '', request(options) {
    const url = new URL(options.url);
    if (url.pathname === '/api/v1/communities/number-theory') url.searchParams.set('limit', '2');
    fetch(url, { method: options.method, headers: options.header })
      .then(async result => options.success({ statusCode: result.status, data: await result.json() }))
      .catch(error => options.fail(error));
  }};
  const modulePath = require.resolve('../pages/community/detail'); delete require.cache[modulePath]; require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(value) { Object.assign(this.data, value); } });
  try {
    sql(update, '102', '2098-01-01T00:00:00Z', '2100-01-01T00:00:00Z');
    sql(update, '103', '2100-01-01T00:00:00Z', '2098-01-01T00:00:00Z');
    const first = page.onLoad({ slug: 'number-theory' }); page.onShow(); await first;
    assert.deepEqual(page.data.items.map(item => item.id), [102, 103]);
    const webActivity = await (await fetch(`${origin}/communities/number-theory?sort=activity`)).text();
    assert.ok(webActivity.includes('紧性假设是否还能省去') && webActivity.includes('公开笔记：零点分布'));
    assert.ok(webActivity.indexOf('紧性假设是否还能省去') < webActivity.indexOf('公开笔记：零点分布'));
    await page.setSort({ currentTarget: { dataset: { sort: 'new' } } });
    assert.deepEqual(page.data.items.map(item => item.id), [103, 102]);
    assert.ok(page.data.nextCursor);
    await page.loadMore();
    assert.equal(page.data.state, 'ok'); assert.ok(page.data.items.length > 2);
    const webNew = await (await fetch(`${origin}/communities/number-theory?sort=new`)).text();
    assert.ok(webNew.includes('紧性假设是否还能省去') && webNew.includes('公开笔记：零点分布'));
    assert.ok(webNew.indexOf('公开笔记：零点分布') < webNew.indexOf('紧性假设是否还能省去'));
  } finally {
    for (const [id, published, activity] of JSON.parse(before)) sql(update, String(id), published, activity);
    page.onUnload();
  }
});

test('community pagination removes a pinned topic withdrawn on the isolated live site', async () => {
  let definition;
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.Page = value => { definition = value; };
  global.wx = {
    getStorageSync: () => '',
    request(options) {
      const url = new URL(options.url);
      if (url.pathname === '/api/v1/communities/number-theory') url.searchParams.set('limit', '2');
      fetch(url, { method: options.method, headers: options.header })
        .then(async result => options.success({ statusCode: result.status, data: await result.json() }))
        .catch(error => options.fail(error));
    }
  };
  const modulePath = require.resolve('../pages/community/detail'); delete require.cache[modulePath]; require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data },
    setData(value) { Object.assign(this.data, value); } });
  const loaded = page.onLoad({ slug: 'number-theory' }); page.onShow(); await loaded;
  assert.equal(page.data.state, 'ok'); assert.ok(page.data.pinned.some(item => item.id === 101));
  assert.ok(page.data.nextCursor);
  const setState = state => execFileSync('uv', ['run', '--locked', 'python', '-c',
    'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("UPDATE topics SET state=? WHERE id=101", (sys.argv[2],)); c.commit(); c.close()',
    dbPath, state], { cwd: webRoot, stdio: 'pipe' });
  try {
    setState('withdrawn');
    await page.loadMore();
    assert.equal(page.data.state, 'ok');
    assert.equal(page.data.pinned.some(item => item.id === 101), false);
    assert.equal(page.data.items.some(item => item.id === 101), false);
  } finally {
    setState('published');
    page.onUnload();
  }
});

test("discussion attachment reads synthetic bytes and stops after floor withdrawal", async () => {
  let definition;
  const downloads = [];
  const previews = [];
  const documents = [];
  global.Page = (value) => { definition = value; };
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.getCurrentPages = () => [{}, {}];
  global.wx = {
    getStorageSync: () => '',
    request(options) {
      fetch(options.url, { method: options.method, headers: options.header })
        .then(async (res) => options.success({ statusCode: res.status, data: await res.json() }))
        .catch((error) => options.fail(error));
    },
    downloadFile(options) {
      fetch(options.url).then(async (res) => {
        const bytes = Buffer.from(await res.arrayBuffer());
        downloads.push({ status: res.status, bytes });
        options.success({ statusCode: res.status, tempFilePath: 'wxfile://synthetic' });
      }).catch((error) => options.fail(error));
    },
    getFileSystemManager() {
      return { getFileInfo(options) { options.success({ size: downloads.at(-1).bytes.length }); } };
    },
    previewImage(options) { previews.push(options); },
    openDocument(options) { documents.push(options); },
    pageScrollTo() {}
  };
  const modulePath = require.resolve('../pages/discussion/detail');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data }, setData(next, done) { Object.assign(this.data, next); if (done) done(); }
  });
  await page.onLoad({ topicId: '102', postNumber: '3' });
  const event = { currentTarget: { dataset: { number: 3, id: 'demo-image-1' } } };
  await page.openAttachment(event);
  assert.equal(downloads.length, 1);
  assert.deepEqual(downloads[0].bytes.subarray(0, 8), Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]));
  assert.equal(previews.length, 1);
  const pdfEvent = { currentTarget: { dataset: { number: 3, id: 'demo-pdf-1' } } };
  await page.openAttachment(pdfEvent);
  assert.equal(downloads[1].bytes.subarray(0, 5).toString(), '%PDF-');
  assert.equal(documents.length, 1);
  assert.equal(documents[0].showMenu, false);
  const setState = (state) => execFileSync('uv', ['run', '--locked', 'python', '-c',
    'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("UPDATE posts SET state=? WHERE topic_id=102 AND post_number=3", (sys.argv[2],)); c.commit(); c.close()', dbPath, state], { cwd: webRoot });
  try {
    setState('withdrawn');
    await page.openAttachment(event);
    assert.equal(downloads.length, 2);
    assert.equal(previews.length, 1);
    assert.match(page.data.notice, /撤下|不可用/);
    const direct = await fetch(`${origin}/api/v1/attachments/demo-image-1/content`);
    assert.equal(direct.status, 404);
  } finally {
    setState('published');
  }
});

test("account sections load independently against the isolated site", async () => {
  const session = await login("lin.an@campus.example");
  let definition;
  let releasePosts;
  let notificationDone;
  const notificationResponse = new Promise((resolve) => { notificationDone = resolve; });
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { apiBase: origin } });
  global.wx = {
    getStorageSync: () => JSON.stringify(session),
    setStorageSync: (_, value) => Object.assign(session, JSON.parse(value)),
    request(options) {
      const send = () => fetch(options.url, { method: options.method, headers: options.header })
        .then(async (response) => {
          options.success({ statusCode: response.status, data: await response.json() });
          if (options.url.endsWith('/me/notifications')) notificationDone();
        }).catch(() => options.fail({ errMsg: 'network unavailable' }));
      if (options.url.endsWith('/me/posts')) releasePosts = send;
      else send();
    }
  };
  const modulePath = require.resolve("../pages/me/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data }, displayOwner: `${origin}\u0000${session.user.forumUserId}`,
    setData(next) { Object.assign(this.data, next); }
  });
  const pending = page.refresh();
  let timeout;
  try {
    await Promise.race([notificationResponse, new Promise((_, reject) => {
      timeout = setTimeout(() => reject(new Error('notification response timed out')), 5000);
    })]);
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(page.data.postsState, 'loading');
    assert.equal(page.data.notificationsState, 'ready');
  } finally {
    clearTimeout(timeout);
    releasePosts();
    await pending;
  }
  assert.equal(page.data.postsState, 'ready');
  assert.equal(page.data.handle, session.user.handle);
  assert.equal(page.data.profileState, 'ready');
});

test("visitor sees only published contributions and rechecks a withdrawn topic on return", async () => {
  const author = await login("lin.an@campus.example");
  const staff = await login("s1@campus.example");
  const makeTopic = (title, intentId) => as(author, "/api/v1/discussions", { method: "POST", json: proofBody({
    communityId: "number-theory", title, sourceMarkdown: "隔离验收正文。", intentId,
    topicKind: intentId === 'profile-pending-01' ? 'new_question' : 'proof_attempt'
  }) });
  const pending = await makeTopic("仅本人可见的待审主题", "profile-pending-01");
  const published = await makeTopic("公开资料验收主题", "profile-public-01");
  assert.equal(pending.status, 200);
  assert.equal(published.status, 200);
  const approved = await as(staff, `/api/v1/staff/topics/${published.body.topicId}/decision`, {
    method: "POST", json: { action: "approve", expectedVersion: 1, reason: "隔离测试", intentId: "profile-approve-01" }
  });
  assert.equal(approved.status, 200, JSON.stringify(approved.body));

  let definition;
  const navigation = [];
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.getCurrentPages = () => [{}, {}];
  global.wx = {
    getStorageSync: () => "",
    request(options) {
      fetch(options.url, { method: options.method, headers: options.header })
        .then(async (response) => options.success({ statusCode: response.status, data: await response.json() }))
        .catch(() => options.fail({ errMsg: "network unavailable" }));
    },
    navigateTo({ url }) { navigation.push(url); },
    navigateBack() {}, switchTab() {}
  };
  const modulePath = require.resolve("../pages/user/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    setData(next) { Object.assign(this.data, next); }
  });
  await page.onLoad({ handle: "lin-an" });
  page.onShow();
  assert.equal(page.data.state, "ready");
  assert.equal(page.data.profile.contributions.some((item) => item.topicId === published.body.topicId), true);
  assert.equal(page.data.profile.contributions.some((item) => item.topicId === pending.body.topicId), false);
  assert.doesNotMatch(JSON.stringify(page.data.profile), /lin\.an@|netPoints|pointsDelta/);
  page.openContribution({ currentTarget: { dataset: { id: published.body.topicId } } });
  assert.equal(navigation[0], `/pages/discussion/detail?topicId=${published.body.topicId}&postNumber=1`);
  global.wx.getStorageSync = () => JSON.stringify(author);
  const mePath = require.resolve('../pages/me/index'); delete require.cache[mePath]; require(mePath);
  const me = Object.assign({}, definition, { displayOwner: `${origin}\u0000${author.user.forumUserId}`,
    noticeVisible: true, data: { ...definition.data }, setData(next) { Object.assign(this.data, next); } });
  await me.refresh();
  assert.equal(me.data.topics.find(t => t.topicId === published.body.topicId).stateLabel, '已公开');
  assert.equal(me.data.topics.find(t => t.topicId === pending.body.topicId).stateLabel, '待审');
  assert.equal(me.data.topics.find(t => t.topicId === published.body.topicId).topicKindLabel, '证明尝试');
  assert.equal(me.data.topics.find(t => t.topicId === pending.body.topicId).topicKindLabel, '新问题');
  me.openTopic({ currentTarget: { dataset: { topic: published.body.topicId } } });
  assert.equal(navigation[1], `/pages/discussion/detail?topicId=${published.body.topicId}&postNumber=1`);
  page.onHide();
  // Only this test's temporary SQLite is changed to model a later withdrawal.
  execFileSync("uv", ["run", "--locked", "python", "-c",
    "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute(\"UPDATE topics SET state='withdrawn' WHERE id=?\", (int(sys.argv[2]),)); c.commit(); c.close()",
    dbPath, String(published.body.topicId)], { cwd: webRoot, stdio: "pipe" });
  await page.onShow();
  assert.equal(page.data.profile.contributions.some((item) => item.topicId === published.body.topicId), false);
  // An old list may still offer the link, but the discussion itself must recheck the server.
  me.openTopic({ currentTarget: { dataset: { topic: published.body.topicId } } });
  const discussionPath = require.resolve('../pages/discussion/detail'); delete require.cache[discussionPath]; require(discussionPath);
  const discussion = Object.assign({}, definition, { data: { ...definition.data },
    setData(next, done) { Object.assign(this.data, next); if (done) done(); } });
  await discussion.onLoad({ topicId: String(published.body.topicId), postNumber: '1' });
  assert.equal(discussion.data.posts.length, 0);
  assert.equal(discussion.data.topicKindLabel, '');
  assert.notEqual(discussion.data.targetState, 'visible');
  await me.refresh();
  assert.equal(me.data.topics.find(t => t.topicId === published.body.topicId).stateLabel, '已撤下');
  const count = navigation.length;
  me.openTopic({ currentTarget: { dataset: { topic: published.body.topicId } } });
  assert.equal(navigation.length, count);

});

function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

async function login(email, secret = password) {
  const result = await callApi(fetch, origin, {
    method: "POST",
    path: "/api/v1/auth/login",
    json: { email, password: secret }
  });
  assert.equal(result.status, 200, JSON.stringify(result.body));
  return loginSession(createSession(), result.body, origin);
}

function as(session, pathName, options = {}) {
  return callApi(fetch, origin, { ...options, path: pathName, token: session.token });
}

test.before(async () => {
  const port = await freePort();
  origin = `http://127.0.0.1:${port}`;
  child = spawn(
    "uv",
    ["run", "uvicorn", "site_app.main:app", "--host", "127.0.0.1", "--port", String(port)],
    {
      cwd: webRoot,
      env: {
        ...process.env,
        SITE_ENV: "test",
        DEMO_FIXTURES: "1",
        COMMUNITY_DB: dbPath,
        SESSION_SECRET: "isolation-secret-l9-session",
        PUBLIC_ORIGIN: origin
      }
    }
  );
  let logged = "";
  child.stderr.on("data", (chunk) => {
    logged += chunk.toString();
  });
  for (let attempt = 0; attempt < 50; attempt += 1) {
    const health = await callApi(fetch, origin, { path: "/health/live" });
    if (health.ok) return;
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error(logged || "隔离站点没有启动");
});

test.after(() => {
  if (child && child.pid) {
    try {
      execFileSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
    } catch (error) {
      // 进程已经退出时 taskkill 会失败。
    }
  }
  for (let attempt = 0; attempt < 20; attempt += 1) {
    try {
      fs.rmSync(dbPath, { force: true });
      fs.rmSync(`${dbPath}-wal`, { force: true });
      fs.rmSync(`${dbPath}-shm`, { force: true });
      return;
    } catch (error) {
      const until = Date.now() + 100;
      while (Date.now() < until) {
        // 等数据库句柄释放。
      }
    }
  }
});

test("logout response loss and revoked session recovery use the isolated server", async () => {
  const session = await login("lin.an@campus.example");
  session.drafts = { proof: { title: "合成草稿" } };
  let stored = session;
  let definition;
  let loseLogout = true;
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { apiBase: origin } });
  global.wx = {
    getStorageSync: () => JSON.stringify(stored),
    setStorageSync: (_, value) => { stored = JSON.parse(value); },
    request(options) {
      fetch(options.url, {
        method: options.method,
        headers: options.header,
        body: options.data ? JSON.stringify(options.data) : undefined
      }).then(async (response) => {
        const data = await response.json();
        if (loseLogout && options.url.endsWith("/api/v1/auth/logout")) {
          loseLogout = false;
          options.fail({ errMsg: "simulated lost response" });
        } else {
          options.success({ statusCode: response.status, data });
        }
      }).catch(() => options.fail({ errMsg: "network unavailable" }));
    }
  };
  const modulePath = require.resolve("../pages/me/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data, signedIn: true },
    displayOwner: `${origin}\u0000${session.user.forumUserId}`,
    setData(next) { Object.assign(this.data, next); }
  });
  await page.logout();
  assert.equal(stored.token, session.token);
  assert.equal((await as(session, "/api/v1/me")).status, 401);
  assert.match(page.data.message, /未确认/);
  await page.logout();
  assert.equal(stored.token, null);
  assert.deepEqual(stored.drafts, {});

  stored = await login("lin.an@campus.example");
  stored.drafts = { proof: { title: "待恢复草稿" } };
  assert.equal((await as(stored, "/api/v1/auth/logout", { method: "POST" })).status, 200);
  await page.refresh();
  assert.equal(stored.token, null);
  assert.equal(page.data.signedIn, false);
  assert.equal(stored.suspendedDrafts[0].drafts.proof.title, "待恢复草稿");
  const fresh = await callApi(fetch, origin, {
    method: "POST", path: "/api/v1/auth/login",
    json: { email: "lin.an@campus.example", password }
  });
  const recovered = loginSession(stored, fresh.body, origin);
  assert.equal(recovered.drafts.proof.title, "待恢复草稿");
});

test("news receipt survives a lost response, logout and account switches", async () => {
  let stored = await login("lin.an@campus.example");
  let definition;
  let dropFirstPost = true;
  const calls = [];
  global.Page = (value) => { definition = value; };
  global.getApp = () => ({ globalData: { apiBase: origin } });
  global.wx = {
    getStorageSync: () => JSON.stringify(stored),
    setStorageSync: (_, value) => { stored = JSON.parse(value); },
    request(options) {
      calls.push(options);
      fetch(options.url, {
        method: options.method, headers: options.header,
        body: options.data ? JSON.stringify(options.data) : undefined
      }).then(async (response) => {
        const data = await response.json();
        if (dropFirstPost && options.method === "POST") {
          dropFirstPost = false;
          options.fail({ errMsg: "simulated response loss" });
        } else options.success({ statusCode: response.status, data });
      }).catch(() => options.fail({ errMsg: "network unavailable" }));
    }
  };
  const modulePath = require.resolve("../pages/news/submit");
  delete require.cache[modulePath];
  require(modulePath);
  const newsDefinition = definition;
  const createPage = () => {
    const page = Object.assign({}, newsDefinition, {
      data: { ...newsDefinition.data }, setData(next) { Object.assign(this.data, next); }
    });
    page.onLoad();
    return page;
  };
  const first = createPage();
  for (const [field, value] of Object.entries({
    title: "合成新闻稿", summary: "合成摘要", body: "仅测试正文",
    sourceName: "测试来源", sourceUrl: "https://example.test/news-recovery-l71"
  })) first.edit({ currentTarget: { dataset: { field } }, detail: { value } });
  await first.submit();
  assert.equal(stored.drafts.news.submissionPending, true);
  const originalIntent = stored.drafts.news.intentId;
  const oldToken = stored.token;
  const mePath = require.resolve("../pages/me/index");
  delete require.cache[mePath];
  require(mePath);
  const me = Object.assign({}, definition, {
    displayOwner: `${origin}\u0000${stored.user.forumUserId}`,
    data: { ...definition.data, signedIn: true }, setData(next) { Object.assign(this.data, next); }
  });
  await me.logout();
  assert.equal(stored.token, null);
  assert.equal(stored.suspendedDrafts[0].drafts.news.intentId, originalIntent);
  assert.equal((await callApi(fetch, origin, { path: "/api/v1/me", token: oldToken })).status, 401);
  const response = await callApi(fetch, origin, { method: "POST", path: "/api/v1/auth/login",
    json: { email: "lin.an@campus.example", password } });
  stored = loginSession(stored, response.body, origin);
  assert.equal(stored.drafts.news.intentId, originalIntent);
  const otherResponse = await callApi(fetch, origin, { method: "POST", path: "/api/v1/auth/login",
    json: { email: "qiao.bei@outside.example", password } });
  stored = loginSession(stored, otherResponse.body, origin);
  assert.equal(stored.drafts.news, undefined);
  assert.equal(stored.suspendedDrafts[0].drafts.news.intentId, originalIntent);
  const originalResponse = await callApi(fetch, origin, { method: "POST", path: "/api/v1/auth/login",
    json: { email: "lin.an@campus.example", password } });
  stored = loginSession(stored, originalResponse.body, origin);
  assert.equal(stored.drafts.news.intentId, originalIntent);
  const retry = createPage();
  await retry.submit();
  assert.equal(calls.filter((item) => item.url.endsWith("/api/v1/news/submissions")).length, 1);
  assert.equal(calls.filter((item) => item.method === "GET").length, 1);
  assert.equal(retry.data.ok, true);
  assert.match(retry.data.message, /稿件编号 news-/);
  assert.deepEqual(stored.drafts.news, {});
});

test("returned revision survives reentry and a lost receipt after the server accepted it", async () => {
  let stored = await login("lin.an@campus.example");
  const staff = await login("s1@campus.example");
  const created = await as(stored, "/api/v1/discussions", { method: "POST", json: proofBody({
    communityId: "number-theory", title: "隔离修订回执", sourceMarkdown: "退回前的正文", intentId: "l115-proof"
  }) });
  assert.equal(created.status, 200);
  const id = created.body.topicId;
  const returned = await as(staff, `/api/v1/staff/topics/${id}/decision`, { method: "POST",
    json: { action: "return", reason: "请补充论证", expectedVersion: 1, intentId: "l115-return" } });
  assert.equal(returned.body.state, "needs_revision");
  let definition, dropRevision = true;
  const calls = [], navigation = [];
  global.Page = value => { definition = value; };
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.wx = {
    getStorageSync: () => JSON.stringify(stored), setStorageSync: (_, value) => { stored = JSON.parse(value); },
    navigateTo: value => navigation.push(value.url),
    request(options) {
      calls.push({ method: options.method, url: options.url });
      fetch(options.url, { method: options.method, headers: options.header,
        body: options.data ? JSON.stringify(options.data) : undefined }).then(async response => {
          const data = await response.json();
          if (dropRevision && options.method === 'POST' && options.url.endsWith('/revisions')) {
            dropRevision = false; options.fail({ errMsg: 'synthetic lost response' });
          } else options.success({ statusCode: response.status, data });
        }).catch(error => options.fail(error));
    }
  };
  const mePath = require.resolve('../pages/me/index'); delete require.cache[mePath]; require(mePath);
  const me = Object.assign({}, definition, { displayOwner: `${origin}\u0000${stored.user.forumUserId}`,
    noticeVisible: true, data: { ...definition.data }, setData(next) { Object.assign(this.data, next); } });
  await me.refresh();
  me.revise({ currentTarget: { dataset: { id: String(id) } } });
  assert.equal(navigation.length, 1);
  const composerPath = require.resolve('../pages/composer/index'); delete require.cache[composerPath]; require(composerPath);
  const makeComposer = () => { const page = Object.assign({}, definition, { data: { ...definition.data },
    setData(next) { Object.assign(this.data, next); } }); page.onLoad({ mode: 'revise', topicId: String(id), expectedVersion: '2' }); return page; };
  const page = makeComposer();
  page.edit({ currentTarget: { dataset: { field: 'sourceMarkdown' } }, detail: { value: '已补充的合成证明' } });
  me.revise({ currentTarget: { dataset: { id: String(id) } } });
  assert.equal(stored.drafts.revise.sourceMarkdown, '已补充的合成证明');
  await page.submit();
  assert.equal(stored.drafts.revise.submissionPending, true);
  const originalIntent = stored.drafts.revise.intentId;
  await me.refresh();
  assert.equal(me.data.topics.find(t => t.topicId === id).state, 'pending');
  assert.equal(me.data.hasRevisionDraft, true);
  assert.equal(me.data.revisionDraftPending, true);
  me.resumeRevision();
  assert.match(navigation[navigation.length - 1], /mode=revise/);
  const retry = makeComposer();
  await retry.submit();
  assert.equal(retry.data.ok, true);
  assert.equal(calls.filter(c => c.method === 'POST' && c.url.endsWith('/revisions')).length, 1);
  assert.equal(calls.filter(c => c.method === 'GET' && c.url.includes(`/submissions/revision/${originalIntent}`)).length, 1);
  assert.deepEqual(stored.drafts.revise, {});
});

test("personal feed and block list update together against the isolated site", async () => {
  const session = await login('qiao.bei@outside.example');
  let stored = session, definition;
  global.Page = value => { definition = value; };
  global.getApp = () => ({ globalData: { apiBase: origin } });
  global.wx = {
    getStorageSync: () => JSON.stringify(stored), setStorageSync: (_, value) => { stored = JSON.parse(value); },
    request(options) { fetch(options.url, {method: options.method, headers: options.header,
      body: options.data ? JSON.stringify(options.data) : undefined}).then(async response =>
        options.success({statusCode: response.status, data: await response.json()})).catch(error => options.fail(error)); }
  };
  const path = require.resolve('../pages/me/index'); delete require.cache[path]; require(path);
  const page = Object.assign({}, definition, { displayOwner: `${origin}\u0000${session.user.forumUserId}`,
    noticeVisible: true, data: { ...definition.data, signedIn: true }, setData(next) { Object.assign(this.data, next); } });
  await page.refreshSafety();
  assert.equal(page.data.feedItems.some(x => x.id === 102), true);
  page.data.blockHandle = 'lin-an'; await page.blockUser();
  assert.equal(page.data.feedItems.some(x => x.id === 102), false);
  assert.equal(page.data.blockedUsers.some(x => x.handle === 'lin-an'), true);
  assert.equal((await callApi(fetch, origin, {path:'/api/v1/discussions/102?postNumber=3'})).status, 200);
  await page.unblockListed({currentTarget:{dataset:{handle:'lin-an'}}});
  assert.equal(page.data.feedItems.some(x => x.id === 102), true);
  assert.equal(page.data.blockedUsers.some(x => x.handle === 'lin-an'), false);
});

test("my reports follow private processing status on the isolated site", async () => {
  const reporter = await login('lin.an@campus.example'), other = await login('qiao.bei@outside.example');
  const staff = await login('s1@campus.example');
  const made = await as(reporter, '/api/v1/reports', {method:'POST',json: reportBody({
    topicId:102,postNumber:2,ruleCode:'abuse',note:'仅站务可见的合成说明',intentId:'l118-mini-report'})});
  assert.equal(made.status,200);
  let definition;
  global.Page = value => { definition = value; };
  global.getApp = () => ({globalData:{apiBase:origin}});
  global.wx = {getStorageSync:()=>JSON.stringify(reporter),request(options){
    fetch(options.url,{method:options.method,headers:options.header}).then(async response=>
      options.success({statusCode:response.status,data:await response.json()})).catch(error=>options.fail(error));}};
  const path=require.resolve('../pages/me/index');delete require.cache[path];require(path);
  const page=Object.assign({},definition,{displayOwner:`${origin}\u0000${reporter.user.forumUserId}`,noticeVisible:true,
    data:{...definition.data,signedIn:true},setData(next){Object.assign(this.data,next)}});
  await page.refreshReports();
  assert.equal(page.data.myReports.find(x=>x.reportId===made.body.reportId).statusLabel,'处理中');
  const decision=await as(staff,'/api/v1/staff/decisions',{method:'POST',json:{reportId:made.body.reportId,
    action:'close',pointsDelta:0,reason:'仅站务处理理由',expectedVersion:1,intentId:'l118-mini-close'}});
  assert.equal(decision.status,200);
  await page.refreshReports();
  assert.equal(page.data.myReports.find(x=>x.reportId===made.body.reportId).statusLabel,'已处理');
  assert.doesNotMatch(JSON.stringify(page.data.myReports),/站务|说明|close/);
  await page.refresh();
  const notice=page.data.notifications.find(x=>x.body.includes(made.body.reportId));
  assert.ok(notice);assert.equal(notice.read,false);assert.equal(notice.topicId,null);
  await page.openNotice({currentTarget:{dataset:{id:notice.id}}});
  assert.equal(page.data.notifications.find(x=>x.id===notice.id).read,true);
  assert.equal(page.data.message,'通知已读。');
  const unrelated=await as(other,'/api/v1/me/reports');
  assert.equal(unrelated.body.items.some(x=>x.reportId===made.body.reportId),false);
});

test("news conflicts and duplicate sources never confirm unsent text on the isolated site", async () => {
  let stored = await login("lin.an@campus.example");
  const original = { title: "原始合成新闻", summary: "摘要", body: "原始正文", sourceName: "合成来源",
    sourceUrl: "https://example.test/l113-existing", intentId: "news-l113-original" };
  const first = await as(stored, "/api/v1/news/submissions", { method: "POST", json: original });
  assert.equal(first.body.duplicate, false);
  stored.drafts = { news: { ...original, body: "需要保留的新正文", submissionPending: false } };
  let definition;
  global.Page = (value) => { definition = value; };
  global.getApp = () => ({ globalData: { apiBase: origin } });
  global.wx = {
    getStorageSync: () => JSON.stringify(stored),
    setStorageSync: (_, value) => { stored = JSON.parse(value); },
    showModal: ({ success }) => success({ confirm: true }),
    request(options) {
      fetch(options.url, { method: options.method, headers: options.header,
        body: options.data ? JSON.stringify(options.data) : undefined })
        .then(async (response) => options.success({ statusCode: response.status, data: await response.json() }))
        .catch((error) => options.fail(error));
    }
  };
  const modulePath = require.resolve("../pages/news/submit");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(next) { Object.assign(this.data, next); } });
  page.onLoad();
  await page.submit();
  assert.equal(page.data.submissionConflict, true);
  await page.checkPriorSubmission();
  assert.match(page.data.message, /不能证明/);
  page.recoverPendingEdit();
  await page.submit();
  assert.equal(page.data.ok, false);
  assert.match(page.data.message, /未作为新稿送出/);
  assert.equal(stored.drafts.news.body, "需要保留的新正文");
  page.edit({ currentTarget: { dataset: { field: "sourceUrl" } }, detail: { value: "https://example.test/l113-new" } });
  await page.submit();
  assert.equal(page.data.ok, true);
  assert.deepEqual(stored.drafts.news, {});
});

test("two isolated servers with the same account id do not exchange tokens or drafts", async () => {
  const port = await freePort();
  const secondOrigin = `http://127.0.0.1:${port}`;
  const secondDb = path.join(os.tmpdir(), `community-l70-${process.pid}-${port}.sqlite`);
  const second = spawn("uv", ["run", "uvicorn", "site_app.main:app", "--host", "127.0.0.1", "--port", String(port)], {
    cwd: webRoot,
    env: { ...process.env, SITE_ENV: "test", DEMO_FIXTURES: "1", COMMUNITY_DB: secondDb,
      SESSION_SECRET: "synthetic-l70-only", PUBLIC_ORIGIN: secondOrigin }
  });
  second.stderr.resume();
  try {
    let ready = false;
    for (let attempt = 0; attempt < 50; attempt++) {
      if ((await callApi(fetch, secondOrigin, { path: "/health/live" })).ok) { ready = true; break; }
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
    assert.equal(ready, true);
    let stored = await login("lin.an@campus.example");
    stored.drafts = { proof: { title: "仅第一站草稿" } };
    const app = { globalData: { apiBase: origin } };
    let demoPort;
    let modal;
    let pageDefinition;
    const sentHeaders = [];
    global.getApp = () => app;
    global.Page = (value) => { pageDefinition = value; };
    global.wx = {
      getSystemInfoSync: () => ({ platform: 'devtools' }),
      getAccountInfoSync: () => ({ miniProgram: { envVersion: 'develop' } }),
      getStorageSync: (key) => key === 'community.devPort' ? demoPort : JSON.stringify(stored),
      setStorageSync: (key, value) => { if (key === 'community.devPort') demoPort = value; else stored = JSON.parse(value); },
      showModal: (options) => { modal = options; },
      request(options) {
        sentHeaders.push(options.header);
        fetch(options.url, {
          method: options.method, headers: options.header,
          body: options.data ? JSON.stringify(options.data) : undefined
        }).then(async (response) => options.success({ statusCode: response.status, data: await response.json() }))
          .catch(() => options.fail({ errMsg: "network unavailable" }));
      }
    };
    const { loadSession, saveSession, request } = require("../utils/net");
    const mePath = require.resolve('../pages/me/index');
    delete require.cache[mePath];
    require(mePath);
    const page = Object.assign({}, pageDefinition, { data: { ...pageDefinition.data }, noticeVisible: true,
      setData(value) { Object.assign(this.data, value); } });
    page.editDemoPort({ detail: { value: String(port) } });
    page.changeDemoPort();
    assert.equal(app.globalData.apiBase, origin);
    modal.success({ confirm: true });
    assert.equal(app.globalData.apiBase, secondOrigin);
    assert.equal(stored.token, null);
    assert.equal(stored.suspendedDrafts[0].drafts.proof.title, '仅第一站草稿');
    const denied = await request("/api/v1/me");
    assert.equal(denied.status, 401);
    assert.equal(sentHeaders[0].Authorization, undefined);
    const secondLogin = await callApi(fetch, secondOrigin, { method: "POST", path: "/api/v1/auth/login",
      json: { email: "lin.an@campus.example", password } });
    assert.equal(secondLogin.ok, true);
    const newSession = loginSession(loadSession(), secondLogin.body, secondOrigin);
    assert.equal(newSession.user.forumUserId, "user-a");
    assert.equal(newSession.drafts.proof, undefined);
    saveSession(newSession);
    page.editDemoPort({ detail: { value: new URL(origin).port } });
    page.changeDemoPort();
    modal.success({ confirm: true });
    assert.equal(app.globalData.apiBase, origin);
    const firstLogin = await callApi(fetch, origin, { method: "POST", path: "/api/v1/auth/login",
      json: { email: "lin.an@campus.example", password } });
    const recovered = loginSession(loadSession(), firstLogin.body, origin);
    assert.equal(recovered.drafts.proof.title, "仅第一站草稿");
  } finally {
    if (second.pid) {
      try { execFileSync("taskkill", ["/pid", String(second.pid), "/T", "/F"], { stdio: "ignore" }); }
      catch (_) { /* Child has already exited. */ }
    }
    for (const suffix of ["", "-wal", "-shm"]) {
      for (let attempt = 0; attempt < 20; attempt++) {
        try { fs.rmSync(secondDb + suffix, { force: true }); break; }
        catch (_) { await new Promise((resolve) => setTimeout(resolve, 100)); }
      }
    }
  }
});


test("report page recovers a lost response against the isolated site", async () => {
  const session = await login("lin.an@campus.example");
  const storage = new Map();
  let definition;
  let postCount = 0;
  let acceptedId;
  global.getApp = () => ({ globalData: { apiBase: origin } });
  global.Page = (page) => { definition = page; };
  global.wx = {
    getStorageSync(key) { return key === "community.session" ? JSON.stringify(session) : storage.get(key); },
    setStorageSync(key, value) { storage.set(key, value); },
    removeStorageSync(key) { storage.delete(key); },
    async request(options) {
      const response = await fetch(options.url, {
        method: options.method, headers: options.header,
        body: options.data ? JSON.stringify(options.data) : undefined
      });
      const body = await response.json();
      if (options.method === "POST") {
        postCount++;
        assert.equal(response.status, 200);
        acceptedId = body.reportId;
        options.fail(new Error("response deliberately dropped"));
      } else options.success({ statusCode: response.status, data: body });
    }
  };
  const modulePath = require.resolve("../pages/report/index");
  delete require.cache[modulePath];
  require(modulePath);
  const makePage = () => Object.assign({}, definition, {
    data: { ...definition.data }, setData(value) { Object.assign(this.data, value); }
  });
  const page = makePage();
  page.onLoad({ topicId: "102", postNumber: "2" });
  page.choose({ currentTarget: { dataset: { code: "abuse" } } });
  page.edit({ detail: { value: "隔离测试举报" } });
  await page.submit();
  const reopened = makePage();
  reopened.onLoad({ topicId: "102", postNumber: "2" });
  await reopened.submit();
  assert.equal(postCount, 1);
  assert.equal(reopened.data.ok, true);
  assert.ok(reopened.data.message.includes(acceptedId));
});

test("mismatched reply receipt can be reviewed and edited before a new isolated-site submission", async () => {
  const session = await login("lin.an@campus.example");
  const intent = `l101-other-topic-${process.pid}`;
  const earlier = await as(session, "/api/v1/discussions/105/replies", {
    method: "POST", json: { sourceMarkdown: "另一讨论的合成回复", intentId: intent }
  });
  assert.equal(earlier.status, 200);
  let stored = { ...session, drafts: { ...session.drafts, question: {
    intentId: intent, sourceMarkdown: "本楼需要核对的合成回复", topicId: "102", postNumber: "3",
    excerpt: "仍需紧性假设", submissionPending: true
  } } };
  let definition, modal;
  const methods = [];
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.wx = {
    getStorageSync: (key) => key === "community.session" ? JSON.stringify(stored) : "",
    setStorageSync(key, value) { if (key === "community.session") stored = JSON.parse(value); },
    showModal(options) { modal = options; },
    request(options) {
      methods.push(options.method);
      fetch(options.url, { method: options.method, headers: options.header,
        body: options.data ? JSON.stringify(options.data) : undefined })
        .then(async (response) => options.success({ statusCode: response.status, data: await response.json() }))
        .catch((error) => options.fail(error));
    }
  };
  const modulePath = require.resolve("../pages/composer/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data }, setData(next) { Object.assign(this.data, next); }
  });
  page.onLoad({ mode: "question", topicId: "102", postNumber: "3" });
  await page.submit();
  assert.deepEqual(methods, ["GET"]);
  assert.equal(page.data.submissionPending, true);
  assert.equal(page.data.ok, false);
  page.recoverPendingEdit();
  modal.success({ confirm: true });
  assert.deepEqual(methods, ["GET"]);
  assert.notEqual(stored.drafts.question.intentId, intent);
  assert.equal(stored.drafts.question.sourceMarkdown, "本楼需要核对的合成回复");
  await page.submit();
  assert.deepEqual(methods, ["GET", "POST"]);
  assert.equal(page.data.ok, true);
  const discussion = await callApi(fetch, origin, { path: "/api/v1/discussions/102" });
  assert.ok(discussion.body.posts.some((post) => post.sourceMarkdown === "本楼需要核对的合成回复" &&
    post.quoteRef && post.quoteRef.topicId === 102 && post.quoteRef.postNumber === 3));
});

test("confirmed closure clears only its pending report against the isolated site", async () => {
  const email = "l77.report.close@outside.example";
  const secret = "mailbox-pass";
  const registered = await callApi(fetch, origin, {
    method: "POST", path: "/api/v1/auth/register",
    json: { email, handle: "l77-report-close", nickname: "注销联验账号", password: secret }
  });
  assert.equal(registered.status, 200, JSON.stringify(registered.body));
  const mailbox = await callApi(fetch, origin, { path: "/api/v1/demo/mailbox" });
  const verification = mailbox.body.items.find((item) => item.email === email && !item.consumed);
  assert.ok(verification);
  assert.equal((await callApi(fetch, origin, { method: "POST", path: "/api/v1/auth/verify", json: { token: verification.token } })).status, 200);
  const session = await login(email, secret);
  const otherSession = await login("lin.an@campus.example");
  const storage = new Map([["community.session", JSON.stringify(session)]]);
  const otherKey = `community.report.pending.${encodeURIComponent(origin)}.${encodeURIComponent(otherSession.user.forumUserId)}.102.2`;
  const otherRecord = { topicId: 102, postNumber: 2, ruleCode: "spam", note: "另一账号", intentId: "l77-other" };
  storage.set(otherKey, otherRecord);
  let definition;
  let reportPosts = 0;
  global.getApp = () => ({ globalData: { apiBase: origin } });
  global.Page = (page) => { definition = page; };
  global.wx = {
    getStorageSync: (key) => storage.get(key),
    setStorageSync: (key, value) => storage.set(key, value),
    removeStorageSync: (key) => storage.delete(key),
    getStorageInfoSync: () => ({ keys: [...storage.keys()] }),
    request(options) {
      fetch(options.url, {
        method: options.method, headers: options.header,
        body: options.data ? JSON.stringify(options.data) : undefined
      }).then(async (response) => {
        const data = await response.json();
        if (options.url.endsWith("/api/v1/reports") && options.method === "POST") {
          reportPosts++;
          if (response.status !== 200) throw Error(`report status ${response.status}`);
          options.fail({ errMsg: "simulated lost report response" });
        } else options.success({ statusCode: response.status, data });
      }).catch((error) => options.fail({ errMsg: String(error) }));
    }
  };
  const reportModule = require.resolve("../pages/report/index");
  delete require.cache[reportModule];
  require(reportModule);
  const reportPage = Object.assign({}, definition, { data: { ...definition.data }, setData(value) { Object.assign(this.data, value); } });
  reportPage.onLoad({ topicId: "102", postNumber: "2" });
  reportPage.choose({ currentTarget: { dataset: { code: "abuse" } } });
  reportPage.edit({ detail: { value: "L77 隔离举报" } });
  await reportPage.submit();
  assert.equal(reportPosts, 1);
  assert.equal(reportPage.data.submissionPending, true);
  const ownerKey = reportPage.storageKey;
  const pending = storage.get(ownerKey);
  assert.ok(pending && pending.intentId);
  const receipt = await as(session, `/api/v1/me/submissions/report/${encodeURIComponent(pending.intentId)}`);
  assert.equal(receipt.body.found, true, JSON.stringify(receipt.body));

  const meModule = require.resolve("../pages/me/index");
  delete require.cache[meModule];
  require(meModule);
  const me = Object.assign({}, definition, {
    data: { ...definition.data, closureEmail: email, closurePassword: secret, confirmation: "注销社区账号" },
    displayOwner: `${origin}\u0000${session.user.forumUserId}`,
    setData(value) { Object.assign(this.data, value); }
  });
  await me.closeAccount();
  assert.match(me.data.message, /注销回执/);
  assert.equal(storage.has(ownerKey), false);
  assert.deepEqual(storage.get(otherKey), otherRecord);
  assert.equal(JSON.parse(storage.get("community.session")).token, null);
  assert.equal((await as(session, "/api/v1/me")).status, 401);
  assert.equal((await as(otherSession, "/api/v1/me")).status, 200);
});

test("same account, problem and floor across the shared client", async () => {
  const home = await callApi(fetch, origin, { path: "/api/v1/home" });
  assert.deepEqual(home.body.topTopics.map((item) => item.id), demo.topTopicIds);
  const floor = await callApi(fetch, origin, { path: "/api/v1/discussions/102?postNumber=3" });
  assert.equal(floor.body.targetPostNumber, 3);
  assert.equal(floor.body.targetState, "visible");
  const third = floor.body.posts.find((post) => post.postNumber === 3);
  assert.equal(third.sourceMarkdown.includes("仍需紧性假设"), true);
  assert.equal(third.sourceMarkdown.includes("pmatrix"), true);
  const problem = await callApi(fetch, origin, { path: "/api/v1/problems/Q-A" });
  assert.equal(problem.body.problemUid, "Q-A");
  assert.equal(problem.body.overallStatus, "pending_verification");
  const search = await callApi(fetch, origin, { path: "/api/v1/search?q=" + encodeURIComponent("数论") });
  assert.equal(search.body.items[0].id, "Q-A");
  const missing = await callApi(fetch, origin, { path: "/api/v1/discussions/999999" });
  assert.equal(missing.ok, false);
  const empty = await callApi(fetch, origin, { path: "/api/v1/communities/empty-seminar" });
  assert.equal(empty.body.items.length, 0);

  const registered = await callApi(fetch, origin, {
    method: "POST",
    path: "/api/v1/auth/register",
    json: {
      email: "new.phone@campus.example",
      handle: "new-phone",
      nickname: "手机新生",
      password: "mailbox-pass"
    }
  });
  assert.equal(registered.body.emailVerified, false);
  const mailbox = await callApi(fetch, origin, { path: "/api/v1/demo/mailbox" });
  const token = mailbox.body.items.find((item) => item.email === "new.phone@campus.example" && !item.consumed).token;
  assert.equal((await callApi(fetch, origin, { method: "POST", path: "/api/v1/auth/verify", json: { token } })).ok, true);

  const phone = await login("new.phone@campus.example", "mailbox-pass");
  const phoneAgain = await login("new.phone@campus.example", "mailbox-pass");
  assert.equal(phone.user.forumUserId, phoneAgain.user.forumUserId);
  assert.equal(phone.user.emailVerified, true);

  const unverified = await login("wei.wei@campus.example");
  const denied = await as(unverified, "/api/v1/discussions", {
    method: "POST",
    json: proofBody({
      communityId: "number-theory",
      title: "未验证不能发",
      sourceMarkdown: "正文",
      intentId: "phone-unverified"
    })
  });
  assert.equal(denied.status, 403);

  const authorWeb = await login("lin.an@campus.example");
  const authorApp = await login("lin.an@campus.example");
  assert.equal(authorWeb.user.forumUserId, "user-a");
  assert.equal(authorApp.user.forumUserId, authorWeb.user.forumUserId);
  const proof = proofBody({
    communityId: "number-theory",
    title: "我公开讲解的证明",
    sourceMarkdown: "紧性假设用于取极限。关联 Q-A。",
    problemUid: "Q-A",
    intentId: "cross-proof-01"
  });
  const first = await as(authorWeb, "/api/v1/discussions", { method: "POST", json: proof });
  const retry = await as(authorApp, "/api/v1/discussions", { method: "POST", json: proof });
  assert.equal(first.body.state, "pending");
  assert.equal(retry.body.topicId, first.body.topicId);
  assert.equal((await callApi(fetch, origin, { path: `/api/v1/discussions/${first.body.topicId}` })).status, 404);

  const staffOne = await login("s1@campus.example");
  const returned = await as(staffOne, `/api/v1/staff/topics/${first.body.topicId}/decision`, {
    method: "POST",
    json: { action: "return", reason: "请写明紧性用在哪一步。", expectedVersion: 1, intentId: "cross-return-01" }
  });
  assert.equal(returned.body.state, "needs_revision");
  const mine = await as(authorApp, "/api/v1/me/posts");
  assert.equal(mine.body.topics.some((item) => item.reviewReason === "请写明紧性用在哪一步。"), true);
  const revised = await as(authorApp, `/api/v1/discussions/${first.body.topicId}/revisions`, {
    method: "POST",
    json: { sourceMarkdown: "修订后的证明：紧性假设用于取极限。", expectedVersion: 2, intentId: "cross-revise-01" }
  });
  const staffTwo = await login("s2@campus.example");
  const approved = await as(staffTwo, `/api/v1/staff/topics/${first.body.topicId}/decision`, {
    method: "POST",
    json: { action: "approve", reason: "可以公开讨论", expectedVersion: revised.body.version, intentId: "cross-approve-01" }
  });
  assert.equal(approved.body.state, "published");
  const published = await callApi(fetch, origin, { path: `/api/v1/discussions/${first.body.topicId}` });
  assert.equal(published.body.posts[0].sourceMarkdown.includes("紧性假设用于取极限"), true);
  assert.equal(published.body.problemUids.includes("Q-A"), true);

  const questioner = await login("qiao.bei@outside.example");
  const asked = await as(questioner, "/api/v1/discussions/102/replies", {
    method: "POST",
    json: questionBody({
      topicId: 102,
      postNumber: 3,
      excerpt: "仍需紧性假设",
      sourceMarkdown: "这一步是否还需要紧性假设？",
      intentId: "cross-question-01"
    })
  });
  assert.equal(asked.body.state, "published");
  const liked = await as(questioner, "/api/v1/discussions/102/posts/3/like", {
    method: "POST",
    json: { desired: true }
  });
  assert.equal(liked.body.liked, true);
  assert.equal(liked.body.likeCount, 1);
  const questioned = await callApi(fetch, origin, { path: "/api/v1/discussions/102?postNumber=3" });
  const reply = questioned.body.posts.find((post) => post.postNumber === asked.body.postNumber);
  assert.equal(reply.quoteRef.postNumber, 3);
  assert.equal(questioned.body.targetPostNumber, 3);
  const likedFloor = questioned.body.posts.find((post) => post.postNumber === 3);
  assert.equal(likedFloor.likeCount, 1);
  const inbox = await as(authorWeb, "/api/v1/me/notifications");
  const notice = inbox.body.items.find((item) => String(item.body).includes("引用"));
  assert.equal(Boolean(notice), true);
  assert.equal(notice.read, false);
  assert.equal(notice.postNumber, asked.body.postNumber);
  let noticePage;
  let noticeSession = authorWeb;
  let loseReadResponse = true;
  const noticeNavigation = [];
  global.Page = (value) => { noticePage = value; };
  global.getApp = () => ({ globalData: { apiBase: origin } });
  global.wx = {
    getStorageSync: () => JSON.stringify(noticeSession),
    setStorageSync: (_, value) => { noticeSession = JSON.parse(value); },
    navigateTo: ({ url }) => noticeNavigation.push(url),
    request(options) {
      fetch(options.url, { method: options.method, headers: options.header }).then(async (response) => {
        const data = await response.json();
        if (loseReadResponse && options.url.endsWith(`/notifications/${notice.id}/read?includeTargetType=true`)) {
          loseReadResponse = false;
          options.fail({ errMsg: "simulated lost response" });
        } else options.success({ statusCode: response.status, data });
      }).catch(() => options.fail({ errMsg: "network unavailable" }));
    }
  };
  const noticePagePath = require.resolve("../pages/me/index");
  delete require.cache[noticePagePath];
  require(noticePagePath);
  const accountPage = Object.assign({}, noticePage, {
    data: { ...noticePage.data, signedIn: true, notificationsState: "ready", notifications: [notice] },
    displayOwner: `${origin}\u0000${authorWeb.user.forumUserId}`,
    setData(next) { Object.assign(this.data, next); }
  });
  const noticeEvent = { currentTarget: { dataset: { id: notice.id, topic: 999, post: 999 } } };
  await accountPage.openNotice(noticeEvent);
  assert.deepEqual(noticeNavigation, []);
  assert.match(accountPage.data.message, /未确认|无法确认/);
  assert.equal((await as(authorWeb, "/api/v1/me/notifications")).body.items.find((item) => item.id === notice.id).read, true);
  await accountPage.openNotice(noticeEvent);
  assert.deepEqual(noticeNavigation, [`/pages/discussion/detail?topicId=102&postNumber=${notice.postNumber}`]);
  const marked = await as(authorWeb, `/api/v1/me/notifications/${notice.id}/read`, { method: "POST" });
  assert.equal(marked.body.read, true);
  const setTestFloorState = (state) => execFileSync("uv", ["run", "--locked", "python", "-c",
    "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('UPDATE posts SET state=? WHERE topic_id=? AND post_number=?', (sys.argv[2], 102, int(sys.argv[3]))); c.commit(); c.close()",
    dbPath, state, String(notice.postNumber)], { cwd: webRoot, stdio: "pipe" });
  try {
    // Only this isolated database is changed to model a previously shared floor being withdrawn.
    setTestFloorState("withdrawn");
    const withdrawn = await callApi(fetch, origin, { path: `/api/v1/discussions/102?postNumber=${notice.postNumber}` });
    assert.equal(withdrawn.body.targetState, "withdrawn");
    assert.equal(withdrawn.body.posts.some((post) => post.postNumber === notice.postNumber), false);
    assert.equal((await as(authorWeb, "/api/v1/me/notifications")).body.items.find((item) => item.id === notice.id), undefined);
    let discussionDefinition;
    global.Page = (value) => { discussionDefinition = value; };
    global.getCurrentPages = () => [{}, {}];
    const discussionPath = require.resolve("../pages/discussion/detail");
    delete require.cache[discussionPath];
    require(discussionPath);
    const discussionPage = Object.assign({}, discussionDefinition, {
      data: { ...discussionDefinition.data },
      setData(next, done) { Object.assign(this.data, next); if (done) done(); }
    });
    await discussionPage.onLoad({ topicId: "102", postNumber: String(notice.postNumber) });
    assert.equal(discussionPage.data.targetState, "withdrawn");
    assert.equal(discussionPage.data.posts.some((post) => post.postNumber === notice.postNumber), false);
  } finally {
    setTestFloorState("published");
  }
  const profile = await as(authorApp, "/api/v1/me", {
    method: "PUT",
    json: {
      nickname: "林安跨端名",
      bio: "小程序与网页共用资料。",
      researchAreas: ["数论"],
      campusBadgeVisible: true
    }
  });
  assert.equal(profile.body.campusBadge, true);
  const authorPublic = publicUserView((await callApi(fetch, origin, { path: "/api/v1/users/lin-an" })).body);
  assert.equal(authorPublic.nickname, "林安跨端名");
  assert.equal(authorPublic.campusBadge, true);

  const report = await as(authorWeb, "/api/v1/reports", {
    method: "POST",
    json: reportBody({
      topicId: 102,
      postNumber: 2,
      ruleCode: "abuse",
      note: "这是行为问题，不是数学质疑。",
      intentId: "cross-report-01"
    })
  });
  assert.equal(report.body.pointsChanged, false);
  const before = await as(questioner, "/api/v1/me/reputation");
  assert.equal(before.body.netPoints, 10);
  const decision = await as(staffOne, "/api/v1/staff/decisions", {
    method: "POST",
    json: {
      reportId: report.body.reportId,
      action: "uphold",
      pointsDelta: -3,
      reason: "隔离扣分理由-仅本人",
      expectedVersion: 1,
      restrictionKind: "posting",
      intentId: "cross-decide-01"
    }
  });
  assert.equal((await as(questioner, "/api/v1/me/reputation")).body.netPoints, 7);
  const publicProfile = publicUserView((await callApi(fetch, origin, { path: "/api/v1/users/qiao-bei" })).body);
  assert.equal(JSON.stringify(publicProfile).includes("隔离扣分理由-仅本人"), false);
  const outsider = await as(authorWeb, "/api/v1/staff/users/qiao-bei/reputation");
  assert.equal(outsider.status, 403);
  const appeal = await as(questioner, "/api/v1/me/appeals", {
    method: "POST",
    json: appealBody({ decisionId: decision.body.decisionId, reason: "请另一位站务复核。" })
  });
  const duplicate = await as(questioner, "/api/v1/me/appeals", {
    method: "POST",
    json: appealBody({ decisionId: decision.body.decisionId, reason: "再写一次也不新开。" })
  });
  assert.equal(duplicate.body.appealId, appeal.body.appealId);
  const blocked = await as(staffOne, `/api/v1/staff/appeals/${appeal.body.appealId}/decisions`, {
    method: "POST",
    json: { outcome: "reverse", reason: "原处理人不能复核", expectedVersion: 1, intentId: "cross-bad-appeal" }
  });
  assert.equal(blocked.status, 403);
  const reversed = await as(staffTwo, `/api/v1/staff/appeals/${appeal.body.appealId}/decisions`, {
    method: "POST",
    json: { outcome: "reverse", reason: "撤销这一笔。", expectedVersion: 1, intentId: "cross-reverse-01" }
  });
  assert.equal(reversed.ok, true);
  assert.equal((await as(questioner, "/api/v1/me/reputation")).body.netPoints, 10);
  assert.equal((await callApi(fetch, origin, { path: "/api/v1/problems/Q-A" })).body.overallStatus, "pending_verification");
  const lead = newsSubmissionBody({
    title: "跨端投稿",
    summary: "同一稿件编号",
    body: "正文",
    sourceName: "会员",
    sourceUrl: "https://example.test/cross-lead",
    intentId: "cross-news-01"
  });
  const submitted = await as(authorWeb, "/api/v1/news/submissions", { method: "POST", json: lead });
  const submittedAgain = await as(authorApp, "/api/v1/news/submissions", {
    method: "POST",
    json: { ...lead, intentId: "cross-news-02", title: "重复标题" }
  });
  assert.equal(submitted.status, 200, JSON.stringify(submitted.body));
  assert.equal(submitted.body.state, "draft");
  assert.equal(submittedAgain.body.newsId, submitted.body.newsId);
  const homeAfter = await callApi(fetch, origin, { path: "/api/v1/home" });
  assert.equal(JSON.stringify(homeAfter.body.news).includes("跨端投稿"), false);
  const editor = await login("e@campus.example");
  const queue = await as(editor, "/api/v1/staff/news");
  assert.equal(queue.body.items.some((item) => item.id === submitted.body.newsId && item.origin === "member"), true);

  const beforeFeed = await as(questioner, "/api/v1/me/feed");
  assert.equal(beforeFeed.body.items.some((item) => item.id === 102), true);
  const blockedAuthor = await as(questioner, "/api/v1/me/blocks/lin-an", { method: "PUT" });
  assert.equal(blockedAuthor.body.blocked, true);
  const hiddenFeed = await as(questioner, "/api/v1/me/feed");
  assert.equal(hiddenFeed.body.items.some((item) => item.id === 102), false);
  assert.equal((await callApi(fetch, origin, { path: "/api/v1/discussions/102" })).status, 200);
  const unblocked = await as(questioner, "/api/v1/me/blocks/lin-an", { method: "DELETE" });
  assert.equal(unblocked.body.blocked, false);
  assert.equal((await as(questioner, "/api/v1/me/feed")).body.items.some((item) => item.id === 102), true);

  const email = "mp.close@outside.example";
  const secret = "mailbox-pass";
  const created = await callApi(fetch, origin, {
    method: "POST",
    path: "/api/v1/auth/register",
    json: { email, handle: "mp-close", nickname: "小程序注销", password: secret }
  });
  assert.equal(created.status, 200, JSON.stringify(created.body));
  const deviceA = await login(email, secret);
  const deviceB = await login(email, secret);
  assert.equal((await as(deviceA, "/api/v1/auth/logout", { method: "POST" })).body.accountClosed, false);
  assert.equal((await as(deviceA, "/api/v1/me")).status, 401);
  assert.equal((await as(deviceB, "/api/v1/me")).status, 200);
  const closed = await as(deviceB, "/api/v1/account/closure", {
    method: "POST",
    json: closureBody({
      email,
      password: secret,
      confirmation: "注销社区账号",
      intentId: "mp-close-01"
    })
  });
  assert.equal(closed.status, 200, JSON.stringify(closed.body));
  assert.equal(closed.body.duplicate, false);
  assert.equal(closed.body.wechatUnbindOnly, false);
  const again = await callApi(fetch, origin, {
    method: "POST",
    path: "/api/v1/account/closure",
    json: closureBody({
      email,
      password: secret,
      confirmation: "注销社区账号",
      intentId: "mp-close-02"
    })
  });
  assert.equal(again.body.closureId, closed.body.closureId);
  assert.equal(again.body.duplicate, true);
  assert.equal((await as(deviceA, "/api/v1/me")).status, 401);
  assert.equal((await as(deviceB, "/api/v1/me")).status, 401);
  assert.equal((await as(authorWeb, "/api/v1/me")).status, 200);
});

test('same-floor intent conflict requires review before a new isolated-site reply', async () => {
  const session = await login('lin.an@campus.example');
  const intent = `l112-same-floor-${process.pid}`;
  const oldText = 'L112 isolated earlier reply';
  const newText = 'L112 isolated revised reply';
  const earlier = await as(session, '/api/v1/discussions/102/replies', { method: 'POST', json: {
    sourceMarkdown: oldText, intentId: intent, quoteRef: { topicId: 102, postNumber: 3, excerpt: '' }
  } });
  assert.equal(earlier.status, 200);
  let stored = { ...session, drafts: { ...session.drafts, question: {
    intentId: intent, sourceMarkdown: newText, topicId: '102', postNumber: '3', excerpt: '', submissionPending: false
  } } };
  let definition, modal;
  const methods = [];
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.wx = {
    getStorageSync: (key) => key === 'community.session' ? JSON.stringify(stored) : '',
    setStorageSync(key, value) { if (key === 'community.session') stored = JSON.parse(value); },
    showModal(options) { modal = options; },
    request(options) {
      methods.push(options.method);
      fetch(options.url, { method: options.method, headers: options.header,
        body: options.data ? JSON.stringify(options.data) : undefined })
        .then(async (response) => options.success({ statusCode: response.status, data: await response.json() }))
        .catch((error) => options.fail(error));
    }
  };
  delete require.cache[require.resolve('../pages/composer/index')];
  require('../pages/composer/index');
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(value) { Object.assign(this.data, value); } });
  page.onLoad({ mode: 'question', topicId: '102', postNumber: '3' });
  await page.submit();
  assert.equal(page.data.ok, false);
  assert.equal(page.data.submissionConflict, true);
  assert.equal(stored.drafts.question.submissionConflict, true);
  await page.submit();
  assert.deepEqual(methods, ['POST']);
  page.recoverPendingEdit();
  modal.success({ confirm: true });
  assert.notEqual(page.intentId, intent);
  assert.equal(page.data.sourceMarkdown, newText);
  await page.submit();
  assert.equal(page.data.ok, true);
  const discussion = await callApi(fetch, origin, { path: '/api/v1/discussions/102' });
  assert.equal(discussion.body.posts.filter((post) => post.sourceMarkdown === oldText).length, 1);
  assert.equal(discussion.body.posts.filter((post) => post.sourceMarkdown === newText).length, 1);
});
