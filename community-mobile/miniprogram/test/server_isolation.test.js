const assert = require("node:assert/strict");
const test = require("node:test");
const { loginSession, rememberDraft } = require("../utils/client");

function environment(session) {
  let stored = session;
  let base = "http://127.0.0.1:8000";
  const requests = [];
  global.getApp = () => ({ globalData: { apiBase: base } });
  global.wx = {
    getStorageSync: () => JSON.stringify(stored),
    setStorageSync: (_, value) => { stored = JSON.parse(value); },
    request: (options) => {
      requests.push(options);
      options.success({ statusCode: 200, data: {} });
    }
  };
  return { requests, get stored() { return stored; }, set server(value) { base = value; }, set stored(value) { stored = value; } };
}

test("changing servers never sends an old token or exposes its draft", async () => {
  const a = "http://127.0.0.1:8000";
  const b = "http://127.0.0.1:8001";
  let session = loginSession({ token: null, user: null, generation: 0, drafts: {} },
    { token: "private-token-a", user: { forumUserId: "same-id" } }, a);
  session = rememberDraft(session, "proof", { title: "A private draft" });
  const m = environment(session);
  const { request, loadSession, saveSession } = require("../utils/net");
  m.server = b;
  await request("/api/v1/home");
  assert.equal(m.requests[0].header.Authorization, undefined);
  assert.equal(loadSession().token, null);
  assert.equal(loadSession().suspendedDrafts[0].server, a);
  const bLogin = loginSession(loadSession(), { token: "token-b", user: { forumUserId: "same-id" } }, b);
  saveSession(bLogin);
  assert.equal(bLogin.drafts.proof, undefined);
  m.server = a;
  const aGuest = loadSession();
  const aLogin = loginSession(aGuest, { token: "new-token-a", user: { forumUserId: "same-id" } }, a);
  assert.equal(aLogin.drafts.proof.title, "A private draft");
});

test("legacy sessions with no server are not sent or guessed", async () => {
  const m = environment({
    token: "legacy-token", user: { forumUserId: "same-id" }, generation: 1,
    drafts: { proof: { title: "legacy private draft" } }
  });
  const { request, loadSession } = require("../utils/net");
  await request("/api/v1/home");
  assert.equal(m.requests[0].header.Authorization, undefined);
  assert.equal(loadSession().token, null);
  assert.equal(loadSession().suspendedDrafts[0].server, null);
  const newLogin = loginSession(loadSession(), { token: "new", user: { forumUserId: "same-id" } }, "http://127.0.0.1:8000");
  assert.equal(newLogin.drafts.proof, undefined);
  assert.equal(newLogin.suspendedDrafts[0].drafts.proof.title, "legacy private draft");
});

test("storage failure during migration never exposes the legacy token", async () => {
  const m = environment({
    token: "legacy-token", user: { forumUserId: "same-id" }, generation: 1,
    drafts: { proof: { title: "do not lose" } }
  });
  global.wx.setStorageSync = () => { throw new Error("storage full"); };
  const { request } = require("../utils/net");
  await request("/api/v1/home");
  assert.equal(m.requests[0].header.Authorization, undefined);
  assert.equal(m.stored.token, "legacy-token");
  assert.equal(m.stored.drafts.proof.title, "do not lose");
});

test("legacy draft recovery requires confirmation and never overwrites a new draft", () => {
  const a = "http://127.0.0.1:8000";
  const session = {
    token: "new-token", server: a, user: { forumUserId: "same-id" }, generation: 2,
    drafts: {},
    suspendedDrafts: [{ owner: "same-id", server: null, drafts: { proof: { title: "legacy draft" } } }]
  };
  const m = environment(session);
  let definition;
  let dialog;
  global.Page = (value) => { definition = value; };
  global.wx.showModal = (options) => { dialog = options; };
  const modulePath = require.resolve("../pages/me/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(next) { Object.assign(this.data, next); } });
  page.restoreLegacyDrafts();
  dialog.success({ confirm: false });
  assert.equal(m.stored.drafts.proof, undefined);
  page.restoreLegacyDrafts();
  m.stored.drafts.proof = { title: "newer draft" };
  dialog.success({ confirm: true });
  assert.equal(m.stored.drafts.proof.title, "newer draft");
  assert.equal(m.stored.suspendedDrafts[0].drafts.proof.title, "legacy draft");
  m.stored.drafts.proof = {};
  page.restoreLegacyDrafts();
  dialog.success({ confirm: true });
  assert.equal(m.stored.drafts.proof.title, "legacy draft");
  assert.equal(m.stored.suspendedDrafts, undefined);
});

test("an open composer forgets old contents when the service changes to the same account id", () => {
  const a = "http://127.0.0.1:8000";
  const b = "http://127.0.0.1:8001";
  const session = loginSession({ token: null, user: null, generation: 0, drafts: {} },
    { token: "token-a", user: { forumUserId: "same-id", emailVerified: true } }, a);
  const m = environment(session);
  const { loadSession, saveSession } = require("../utils/net");
  let definition;
  global.Page = (value) => { definition = value; };
  const modulePath = require.resolve("../pages/composer/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(next) { Object.assign(this.data, next); } });
  page.onLoad({ mode: "proof" });
  page.edit({ currentTarget: { dataset: { field: "sourceMarkdown" } }, detail: { value: "A private draft" } });
  m.server = b;
  const next = loginSession(loadSession(), { token: "token-b", user: { forumUserId: "same-id", emailVerified: true } }, b);
  saveSession(next);
  page.onShow();
  assert.equal(page.data.sourceMarkdown, "");
  assert.equal(m.stored.drafts.proof, undefined);
  assert.equal(m.stored.suspendedDrafts[0].drafts.proof.sourceMarkdown, "A private draft");
  assert.match(page.data.message, /服务已变化/);
});

test("private account display clears immediately when the server changes", async () => {
  const a = "http://127.0.0.1:8000";
  const b = "http://127.0.0.1:8001";
  const session = loginSession({ token: null, user: null, generation: 0, drafts: {} },
    { token: "token-a", user: { forumUserId: "same-id" } }, a);
  const m = environment(session);
  const { loadSession, saveSession } = require("../utils/net");
  let definition;
  global.Page = (value) => { definition = value; };
  const modulePath = require.resolve("../pages/me/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data, topics: [{ title: "first server private data" }] },
    displayOwner: `${a}\u0000same-id`,
    setData(next) { Object.assign(this.data, next); }
  });
  m.server = b;
  saveSession(loginSession(loadSession(), { token: "token-b", user: { forumUserId: "same-id" } }, b));
  global.wx.request = (options) => options.success({ statusCode: 200,
    data: { topics: [], replies: [], entries: [], items: [], researchAreas: [] } });
  const pending = page.refresh();
  assert.deepEqual(page.data.topics, []);
  await pending;
  assert.deepEqual(page.data.topics, []);
});

test("stale private actions do not send old data to a new service", async () => {
  const a = "http://127.0.0.1:8000";
  const b = "http://127.0.0.1:8001";
  for (const action of ["closeAccount", "saveProfile", "appeal", "blockUser", "unblockUser", "revise", "openNotice", "openReply", "openTopic"]) {
    const m = environment(loginSession({ token: null, user: null, generation: 0, drafts: {} },
      { token: "token-a", user: { forumUserId: "same-id" } }, a));
    const { loadSession, saveSession } = require("../utils/net");
    let definition;
    global.Page = (value) => { definition = value; };
    global.wx.navigateTo = () => { throw new Error("unexpected navigation"); };
    const modulePath = require.resolve("../pages/me/index");
    delete require.cache[modulePath];
    require(modulePath);
    const page = Object.assign({}, definition, {
      data: { ...definition.data, signedIn: true, closureEmail: "private@example.test",
        closurePassword: "private password", nickname: "private name", reason: "private appeal",
        topics: [{ topicId: 117, version: 1, sourceMarkdown: "private revision" }] },
      displayOwner: `${a}\u0000same-id`,
      setData(next) { Object.assign(this.data, next); }
    });
    m.server = b;
    saveSession(loginSession(loadSession(), { token: "token-b", user: { forumUserId: "same-id" } }, b));
    await page[action]({ currentTarget: { dataset: { id: "117", topic: "102", post: "3" } } });
    assert.equal(m.requests.length, 0, action);
    assert.equal(page.data.signedIn, false, action);
    assert.equal(page.data.closurePassword, "", action);
  }
});

test("a late private action response cannot change the new service account page", async () => {
  const a = "http://127.0.0.1:8000";
  const b = "http://127.0.0.1:8001";
  const m = environment(loginSession({ token: null, user: null, generation: 0, drafts: {} },
    { token: "token-a", user: { forumUserId: "same-id" } }, a));
  let finish;
  global.wx.request = (options) => { finish = options.success; };
  let definition;
  global.Page = (value) => { definition = value; };
  const modulePath = require.resolve("../pages/me/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data, nickname: "first name" },
    displayOwner: `${a}\u0000same-id`,
    setData(next) { Object.assign(this.data, next); }
  });
  const pending = page.saveProfile();
  const { loadSession, saveSession } = require("../utils/net");
  m.server = b;
  saveSession(loginSession(loadSession(), { token: "token-b", user: { forumUserId: "same-id" } }, b));
  page.displayOwner = `${b}\u0000same-id`;
  page.data.message = "new service";
  finish({ statusCode: 200, data: {} });
  await pending;
  assert.equal(page.data.message, "new service");
});
