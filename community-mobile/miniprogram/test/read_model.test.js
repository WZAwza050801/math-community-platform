const test = require("node:test");
const assert = require("node:assert/strict");
const { spawn, execFileSync } = require("node:child_process");
const fs = require("node:fs");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
const { callApi } = require("../utils/client");
const { homeView, discussionView, problemView, searchView, newsDetailView, sourceView, topicKindLabel } = require("../utils/read_model");
const demo = require("../fixtures/demo.json");

test("topic types are explicit and unknown values are not guessed", () => {
  assert.equal(topicKindLabel('discussion'), '普通讨论');
  assert.equal(topicKindLabel('proof_attempt'), '证明尝试');
  assert.equal(topicKindLabel('new_question'), '新问题');
  assert.equal(topicKindLabel(null), '');
  assert.equal(topicKindLabel(undefined), '');
  assert.equal(topicKindLabel('future_kind'), '类型未识别');
  assert.equal(topicKindLabel({}), '类型未识别');
  assert.equal(discussionView({ topic: { title: '主题', topicKind: 'new_question' }, posts: [] }).topicKindLabel, '新问题');
  assert.equal(discussionView(null).topicKindLabel, '');
});

const webRoot = path.resolve(__dirname, "../../../community-web");
const dbPath = path.join(os.tmpdir(), `community-read-${process.pid}.sqlite`);
let child;
let origin;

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

test("fixture home keeps ten ranked posts and an empty failure", () => {
  const home = homeView(demo.home);
  assert.deepEqual(home.topics.map((item) => item.id), demo.topTopicIds);
  assert.equal(home.newsState, "ok");
  const failed = homeView(null, "网络不可用，请稍后重试。");
  assert.equal(failed.newsState, "error");
  assert.equal(failed.topics.length, 0);
  const bare = homeView({ news: [], topTopics: [], topicsState: "ok" });
  assert.equal(bare.newsState, "empty");
  assert.equal(bare.topicsState, "empty");
});

test("long formula stays on the floor and a missing floor is not the title", () => {
  const floor = discussionView(demo.discussion102);
  assert.equal(floor.targetPostNumber, 3);
  assert.equal(floor.problemUid, "Q-A");
  assert.equal(floor.longFormula, true);
  const blocks = floor.posts.find((post) => post.postNumber === 3).contentBlocks;
  assert.ok(blocks.some((block) => block.type === "formula" && block.text.includes("pmatrix")));
  assert.ok(blocks.some((block) => block.type === "code" && block.text.includes("pending")));
  assert.equal(discussionView(null).targetState, "error");
  const problem = problemView(demo.problemQA);
  assert.equal(problem.item.overallStatus, "pending_verification");
  assert.equal(problem.sourceId, "source-01");
  assert.equal(searchView(demo.searchShulun, "数论").items[0].id, "Q-A");
  assert.equal(searchView(null, "", "").state, "empty");
});

test("formula markers in inline and fenced code stay literal", () => {
  const source = "代码 `$$x^2$$` 是例子，金额 $100。\n\n$$y^2$$\n\n```tex\n$$z^2$$\n```";
  const result = discussionView({ posts: [{ postNumber: 3, sourceMarkdown: source }] });
  const blocks = result.posts[0].contentBlocks;
  assert.deepEqual(blocks.filter((block) => block.type === "formula").map((block) => block.text), ["y^2"]);
  assert.ok(blocks.some((block) => block.type === "text" && block.text.includes("代码 `$$x^2$$` 是例子")));
  assert.ok(blocks.some((block) => block.type === "code" && block.text.includes("$$z^2$$")));
});

test("withdrawn discussion and source errors have explicit states", () => {
  const withdrawn = discussionView({ topic: null, posts: [], targetState: "withdrawn", targetPostNumber: 3 });
  assert.equal(withdrawn.targetState, "withdrawn");
  assert.equal(withdrawn.message, "这一楼已经撤下。");
  assert.deepEqual(withdrawn.posts, []);
  const source = sourceView({ id: "source-01", title: "合成讲义", locator: "第 2 节", problemUid: "Q-A" });
  assert.equal(source.source.id, "source-01");
  assert.equal(source.state, "ok");
  assert.equal(sourceView(null, "来源暂不可用。").state, "error");
});

test.before(async () => {
  const port = await freePort();
  origin = `http://127.0.0.1:${port}`;
  child = spawn("uv", ["run", "uvicorn", "site_app.main:app", "--host", "127.0.0.1", "--port", String(port)], {
    cwd: webRoot,
    env: {
      ...process.env,
      SITE_ENV: "test",
      DEMO_FIXTURES: "1",
      COMMUNITY_DB: dbPath,
      SESSION_SECRET: "isolation-secret-l9-read",
      PUBLIC_ORIGIN: origin
    }
  });
  for (let attempt = 0; attempt < 50; attempt += 1) {
    const health = await callApi(fetch, origin, { path: "/health/live" });
    if (health.ok) return;
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error("阅读隔离站点没有启动");
});

test.after(() => {
  if (child && child.pid) {
    try {
      execFileSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
    } catch (error) {
      // 进程已经退出。
    }
  }
  for (let attempt = 0; attempt < 20; attempt += 1) {
    try {
      fs.rmSync(dbPath, { force: true });
      return;
    } catch (error) {
      const until = Date.now() + 100;
      while (Date.now() < until) {
        // 等数据库句柄释放。
      }
    }
  }
});

test("live home, floor, problem and search use the same ids", async () => {
  const home = homeView((await callApi(fetch, origin, { path: "/api/v1/home" })).body);
  assert.deepEqual(home.topics.map((item) => item.id), demo.topTopicIds);
  const floor = discussionView((await callApi(fetch, origin, { path: "/api/v1/discussions/102?postNumber=3" })).body);
  assert.equal(floor.targetPostNumber, 3);
  assert.equal(floor.problemUid, "Q-A");
  assert.equal(floor.longFormula, true);
  const missing = await callApi(fetch, origin, { path: "/api/v1/discussions/999999" });
  assert.equal(discussionView(null, missing.error.message).targetState, "error");
  const problem = problemView((await callApi(fetch, origin, { path: "/api/v1/problems/Q-A" })).body);
  assert.equal(problem.floorTopic, 102);
  assert.equal(problem.floorPost, 3);
  assert.equal(problem.sourceId, "source-01");
  const special = problem.item.events.find((event) => event.id === 'E2');
  const withdrawal = problem.item.events.find((event) => event.id === 'E3');
  assert.equal(special.scopeLabel, '特例');
  assert.equal(special.verificationStatusLabel, '已接纳');
  assert.equal(special.sourceTarget, '/pages/source/index?id=source-02');
  assert.equal(special.supersededByText, 'E3');
  assert.equal(withdrawal.typeLabel, '撤回');
  const source = sourceView((await callApi(fetch, origin, { path: "/api/v1/sources/source-01" })).body);
  assert.equal(source.source.id, "source-01");
  assert.equal(source.source.problemUid, "Q-A");
  const found = searchView((await callApi(fetch, origin, { path: "/api/v1/search?q=" + encodeURIComponent("数论") })).body, "数论");
  assert.equal(found.items[0].id, "Q-A");
  const news = newsDetailView((await callApi(fetch, origin, { path: "/api/v1/news/news-demo-01" })).body);
  assert.equal(news.missing, false);
  assert.equal(news.problemUid, "Q-A");
  assert.equal(news.floorTopic, 102);
  assert.equal(news.floorPost, 3);
});

test("search page opens live news slug and string discussion id", async () => {
  const update = 'import sqlite3,sys; db=sqlite3.connect(sys.argv[1]); db.execute("UPDATE news SET slug = ? WHERE id = ?", ("other-slug", "news-demo-01")); db.commit(); db.close()';
  execFileSync('uv', ['run', '--locked', 'python', '-c', update, dbPath], { cwd: webRoot });
  let definition;
  const navigation = [];
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.Page = (page) => { definition = page; };
  global.wx = {
    getStorageSync() { return ''; },
    navigateTo(options) { navigation.push(options.url); },
    async request(options) {
      try {
        const response = await fetch(options.url, { method: options.method, headers: options.header });
        options.success({ statusCode: response.status, data: await response.json() });
      } catch (error) { options.fail(error); }
    }
  };
  const modulePath = require.resolve('../pages/search/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(value) { Object.assign(this.data, value); } });
  page.onLoad();
  page.onShow();
  page.edit({ detail: { value: '数论' } });
  await page.submit();
  const news = page.data.items.findIndex((item) => item.kind === 'news' && item.id === 'news-demo-01');
  const discussion = page.data.items.findIndex((item) => item.kind === 'discussion' && item.id === '101');
  assert.notEqual(news, -1);
  assert.notEqual(discussion, -1);
  page.open({ currentTarget: { dataset: { index: news } } });
  page.open({ currentTarget: { dataset: { index: discussion } } });
  assert.deepEqual(navigation, ['/pages/news/detail?slug=other-slug', '/pages/discussion/detail?topicId=101&postNumber=1']);
  assert.equal((await callApi(fetch, origin, { path: '/api/v1/news/other-slug' })).ok, true);
});

test("problem page reads all server pages from the isolated synthetic site", async () => {
  const seed = [
    'import sqlite3, sys',
    'db = sqlite3.connect(sys.argv[1])',
    'db.executemany("INSERT INTO problems (problem_uid, title, statement, assumptions, overall_status, scope_kind, parent_uid, classifications) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [(f"Q-Z{i:02d}", f"Synthetic problem {i}", "Synthetic statement", "", "pending_verification", "overall", None, "[]") for i in range(23)])',
    'db.commit()',
    'db.close()'
  ].join('\n');
  execFileSync('uv', ['run', '--locked', 'python', '-c', seed, dbPath], { cwd: webRoot });
  let definition;
  const calls = [];
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.Page = (page) => { definition = page; };
  global.wx = {
    getStorageSync() { return ''; },
    async request(options) {
      calls.push(options.url);
      try {
        const response = await fetch(options.url, { method: options.method, headers: options.header });
        options.success({ statusCode: response.status, data: await response.json() });
      } catch (error) { options.fail(error); }
    }
  };
  const modulePath = require.resolve('../pages/problems/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(value) { Object.assign(this.data, value); } });
  await page.onLoad();
  assert.equal(page.data.items.length, 20);
  assert.ok(page.data.nextCursor);
  await page.loadMore();
  assert.equal(page.data.items.length, 25);
  assert.equal(new Set(page.data.items.map((item) => item.problemUid)).size, 25);
  assert.equal(page.data.nextCursor, null);
  assert.equal(calls.length, 2);
  const original = await callApi(fetch, origin, { path: '/api/v1/problems/Q-A' });
  assert.equal(original.body.overallStatus, 'pending_verification');
});

test("live discussion to problem and evidence returns to the visited floor", async () => {
  let definition;
  const navigation = [];
  const back = [];
  let pages = [];
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.getCurrentPages = () => pages;
  global.Page = (page) => { definition = page; };
  global.wx = {
    getStorageSync() { return ''; },
    navigateTo(options) { navigation.push(options.url); },
    navigateBack(options) { back.push(options.delta); },
    pageScrollTo() {},
    async request(options) {
      try {
        const response = await fetch(options.url, { method: options.method, headers: options.header });
        options.success({ statusCode: response.status, data: await response.json() });
      } catch (error) { options.fail(error); }
    }
  };
  function makePage(moduleName, route) {
    const modulePath = require.resolve(moduleName);
    delete require.cache[modulePath];
    require(modulePath);
    return Object.assign({}, definition, { route, data: { ...definition.data },
      setData(value, done) { Object.assign(this.data, value); if (done) done(); } });
  }
  const discussion = makePage('../pages/discussion/detail', 'pages/discussion/detail');
  pages = [{}, discussion];
  await discussion.onLoad({ topicId: '102', postNumber: '4' });
  discussion.onShow();
  assert.equal(discussion.data.targetState, 'visible');
  discussion.openProblem({ currentTarget: { dataset: { uid: 'Q-A' } } });
  assert.equal(navigation.pop(), '/pages/problems/detail?uid=Q-A&topicId=102&postNumber=4');
  discussion.onHide();
  const problem = makePage('../pages/problems/detail', 'pages/problems/detail');
  pages.push(problem);
  await problem.onLoad({ uid: 'Q-A', topicId: '102', postNumber: '4' });
  problem.onShow();
  assert.equal(problem.data.item.overallStatus, 'pending_verification');
  assert.equal(problem.data.floorPost, 4);
  problem.openEventSource({ currentTarget: { dataset: { id: 'E2' } } });
  assert.equal(navigation.pop(), '/pages/source/index?id=source-02&topicId=102&postNumber=4');
  problem.onHide();
  const source = makePage('../pages/source/index', 'pages/source/index');
  pages.push(source);
  await source.onLoad({ id: 'source-02', topicId: '102', postNumber: '4' });
  assert.equal(source.data.source.problemUid, 'Q-B');
  source.back();
  assert.deepEqual(back, [2]);
  pages = [{}, discussion];
  await discussion.onShow();
  assert.equal(discussion.data.targetState, 'visible');
  assert.equal(discussion.postNumber, 4);
});

test("returning to a withdrawn floor rechecks the isolated live site", async () => {
  let definition;
  const scrolls = [];
  global.getApp = () => ({ globalData: { apiBase: origin, useFixture: false } });
  global.getCurrentPages = () => [{}, {}];
  global.Page = (page) => { definition = page; };
  global.wx = {
    getStorageSync() { return ''; },
    pageScrollTo(options) { scrolls.push(options); },
    async request(options) {
      try {
        const response = await fetch(options.url, { method: options.method, headers: options.header });
        options.success({ statusCode: response.status, data: await response.json() });
      } catch (error) { options.fail(error); }
    }
  };
  const modulePath = require.resolve('../pages/discussion/detail');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(value, done) { Object.assign(this.data, value); if (done) done(); } });
  const initial = page.onLoad({ topicId: '102', postNumber: '3' });
  page.onShow();
  await initial;
  assert.equal(page.data.targetState, 'visible');
  assert.equal(scrolls[0].selector, '#post-3');
  page.onHide();
  const withdraw = 'import sqlite3,sys; db=sqlite3.connect(sys.argv[1]); db.execute("UPDATE posts SET state = ? WHERE topic_id = ? AND post_number = ?", ("withdrawn",102,3)); db.commit(); db.close()';
  execFileSync('uv', ['run', '--locked', 'python', '-c', withdraw, dbPath], { cwd: webRoot });
  const returned = page.onShow();
  assert.deepEqual(page.data.posts, []);
  await returned;
  assert.equal(page.data.targetState, 'withdrawn');
  assert.equal(page.data.posts.some((post) => post.postNumber === 3), false);
  assert.equal(page.onShareAppMessage().title, '数学社区讨论');
  assert.equal(scrolls.length, 1);
});
