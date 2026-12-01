const assert = require("node:assert/strict");
const test = require("node:test");

function mount() {
  let definition;
  let stored = { token: null, user: null, generation: 1, drafts: {} };
  let apiBase = "http://127.0.0.1:8000";
  const requests = [];
  const navigation = [];
  global.Page = (value) => { definition = value; };
  global.getApp = () => ({ globalData: { apiBase } });
  global.wx = {
    getStorageSync: () => JSON.stringify(stored),
    setStorageSync: (_, value) => { stored = JSON.parse(value); },
    request: (options) => requests.push(options),
    switchTab: (options) => navigation.push(options),
    redirectTo: (options) => navigation.push(options)
  };
  const modulePath = require.resolve("../pages/auth/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data, email: "a@example.test", password: "synthetic" },
    setData(next) { Object.assign(this.data, next); }
  });
  return { page, requests, navigation, get stored() { return stored; }, set stored(value) { stored = value; }, set server(value) { apiBase = value; } };
}

const body = (id) => ({ token: `token-${id}`, user: { forumUserId: id, handle: id } });
const finish = (request, data) => request.success({ statusCode: 200, data });

test("a delayed login cannot replace a newer account or server", async () => {
  for (const change of ["account", "server", "hidden", "edit"]) {
    const m = mount();
    const pending = m.page.submit();
    if (change === "account") m.stored = { token: "token-b", server: "http://127.0.0.1:8000", user: { forumUserId: "b" }, generation: 2, drafts: {} };
    else if (change === "server") m.server = "http://127.0.0.1:8001";
    else if (change === "hidden") m.page.onHide();
    else m.page.edit({ currentTarget: { dataset: { field: "email" } }, detail: { value: "b@example.test" } });
    finish(m.requests[0], body("a"));
    await pending;
    assert.equal(m.stored.token, change === "account" ? "token-b" : null);
    assert.equal(m.navigation.length, 0);
  }
});

test("only the latest login response may establish the session", async () => {
  const m = mount();
  const older = m.page.submit();
  const newer = m.page.submit();
  finish(m.requests[1], body("b"));
  await newer;
  finish(m.requests[0], body("a"));
  await older;
  assert.equal(m.stored.user.forumUserId, "b");
  assert.equal(m.navigation.length, 1);
});

test("malformed success never navigates or changes the session", async () => {
  const m = mount();
  const pending = m.page.submit();
  finish(m.requests[0], { user: { forumUserId: "a" } });
  await pending;
  assert.equal(m.stored.token, null);
  assert.equal(m.navigation.length, 0);
  assert.match(m.page.data.message, /登录.*未完成/);
});
