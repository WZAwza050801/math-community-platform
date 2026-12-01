const assert = require("node:assert/strict");
const test = require("node:test");

function mount(respond) {
  let definition;
  let stored = { token: "session-a", server: "http://127.0.0.1:8000", generation: 1, user: { forumUserId: "a", handle: "alice", emailVerified: true }, drafts: {} };
  const requests = [];
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { apiBase: "http://127.0.0.1:8000" } });
  global.wx = {
    getStorageSync() { return JSON.stringify(stored); },
    setStorageSync(key, value) { stored = JSON.parse(value); },
    request(options) {
      requests.push(options);
      try {
        Promise.resolve(respond(options)).then(
          (data) => options.success(data && data.__status
            ? { statusCode: data.__status, data: data.body || {} }
            : { statusCode: 200, data }),
          () => options.fail({ errMsg: "network unavailable" })
        );
      } catch (_) {
        options.fail({ errMsg: "network unavailable" });
      }
    }
  };
  const path = require.resolve("../pages/me/index");
  delete require.cache[path];
  require(path);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    displayOwner: "http://127.0.0.1:8000\u0000a",
    setData(next) { Object.assign(this.data, next); }
  });
  return { page, requests, get stored() { return stored; }, set stored(value) { stored = value; } };
}

function sessionB() {
  return { token: "session-b", server: "http://127.0.0.1:8000", generation: 2, user: { forumUserId: "b", handle: "bob", emailVerified: true }, drafts: { proof: { title: "B draft" } } };
}

function otherResponses(url) {
  if (url.endsWith("/me/reputation")) return { entries: [], netPoints: 0, publicTrustLevel: "normal" };
  if (url.endsWith("/me/notifications")) return { items: [] };
  return { nickname: "Alice", researchAreas: [], publicTrustLevel: "normal" };
}

test("private reputation labels known appeal states and leaves unknown states unconfirmed", async () => {
  const states = ['none', 'open', 'upheld', 'reversed', 'adjusted', 'future', null, '__proto__'];
  const mounted = mount((options) => options.url.endsWith('/me/reputation')
    ? { entries: states.map((appealState) => ({ appealState, reason: '合成', pointsDelta: -3 })), netPoints: 0 }
    : otherResponses(options.url));
  await mounted.page.refresh();
  assert.deepEqual(mounted.page.data.entries.map((entry) => entry.appealStateLabel),
    ['未提交', '待复核', '已维持原决定', '已撤销原决定', '已调整扣分', '状态待核对', '状态待核对', '状态待核对']);
  assert.deepEqual(mounted.page.data.entries.map((entry) => entry.appealState), states);
});

test("a delayed private response cannot replace the newer account page", async () => {
  let finishA;
  const mounted = mount((options) => {
    if (options.header.Authorization === "Bearer session-a" && options.url.endsWith("/me/posts")) {
      return new Promise((resolve) => { finishA = resolve; });
    }
    if (options.url.endsWith("/me/posts")) return { topics: [{ title: "B topic" }], replies: [] };
    if (options.url.endsWith("/me/reputation")) return { entries: [{ reason: "B private", reviewReason: "B review", pointsDelta: -3, effectivePointsDelta: -1, appealState: "adjusted", restrictionKind: "posting", restrictionActive: true, expiresAt: "2099-01-01T00:00:00Z" }], netPoints: 10 };
    if (options.url.endsWith("/me/notifications")) return { items: [] };
    if (options.url.endsWith("/me")) return { nickname: "Bob", researchAreas: [] };
    return { nickname: "Bob", publicTrustLevel: "normal" };
  });
  const first = mounted.page.refresh();
  const sentBeforeSwitch = mounted.requests.length;
  mounted.stored = sessionB();
  const second = mounted.page.refresh();
  await second;
  finishA({ topics: [{ title: "A secret" }], replies: [] });
  await first;
  assert.equal(mounted.page.data.handle, "bob");
  assert.equal(mounted.page.data.topics[0].title, "B topic");
  assert.equal(mounted.page.data.entries[0].reason, "B private");
  assert.equal(mounted.page.data.entries[0].reviewReason, "B review");
  assert.equal(mounted.page.data.entries[0].effectivePointsDelta, -1);
  assert.equal(mounted.page.data.entries[0].restrictionActive, true);
  assert.equal(mounted.page.data.entries[0].expiresAt, "2099-01-01T00:00:00Z");
  assert.equal(mounted.requests.slice(sentBeforeSwitch).filter((r) => r.header.Authorization === "Bearer session-a").length, 0);
});

test("logout failure keeps the session and draft so an uncertain result can be retried", async () => {
  let attempt = 0;
  const mounted = mount(() => {
    if (++attempt === 1) throw new Error("network unavailable");
    return { ok: true, accountClosed: false };
  });
  mounted.stored.drafts = { proof: { title: "待保存的草稿" } };
  mounted.page.data.signedIn = true;
  await mounted.page.logout();
  assert.equal(mounted.stored.token, "session-a");
  assert.equal(mounted.stored.drafts.proof.title, "待保存的草稿");
  assert.equal(mounted.page.data.signedIn, true);
  assert.match(mounted.page.data.message, /未确认.*重试/);
  await mounted.page.logout();
  assert.equal(mounted.stored.token, null);
  assert.deepEqual(mounted.stored.drafts, {});
  assert.equal(mounted.page.data.signedIn, false);
  assert.match(mounted.page.data.message, /已退出/);
});

test("an invalid logout response is not reported as success", async () => {
  const mounted = mount(() => ({}));
  await mounted.page.logout();
  assert.equal(mounted.stored.token, "session-a");
  assert.match(mounted.page.data.message, /未确认.*重试/);
});

test("confirmed logout protects pending drafts without retaining the token", async () => {
  const m = mount(() => ({ ok: true, accountClosed: false }));
  m.stored.drafts = { news: { body: "待确认投稿", intentId: "news-pending-a", submissionPending: true }, proof: {} };
  await m.page.logout();
  assert.equal(m.stored.token, null);
  assert.deepEqual(m.stored.drafts, {});
  assert.equal(m.stored.suspendedDrafts[0].drafts.news.body, "待确认投稿");
  assert.equal(m.stored.suspendedDrafts[0].drafts.proof, undefined);
  assert.equal(m.page.data.hasSuspendedDrafts, true);
  assert.match(m.page.data.message, /草稿.*本机/);
});

test("a storage failure after remote logout preserves the pending local record", async () => {
  const m = mount(() => ({ ok: true, accountClosed: false }));
  m.stored.drafts = { news: { body: "待确认投稿", intentId: "news-pending-a", submissionPending: true } };
  global.wx.setStorageSync = () => { throw new Error("storage full"); };
  await m.page.logout();
  assert.equal(m.stored.drafts.news.intentId, "news-pending-a");
  assert.match(m.page.data.message, /服务器已退出.*本机/);
});

test("logout keeps a draft updated while the server request was pending", async () => {
  let finish;
  const m = mount(() => new Promise((resolve) => { finish = resolve; }));
  m.stored.drafts = { news: { body: "旧正文" } };
  const pending = m.page.logout();
  m.stored.drafts.news.body = "刚刚更新的正文";
  finish({ ok: true, accountClosed: false });
  await pending;
  assert.equal(m.stored.suspendedDrafts[0].drafts.news.body, "刚刚更新的正文");
});

test("account closure removes current drafts while keeping another account's suspended drafts", async () => {
  const m = mount(() => ({ closureId: "closure-a" }));
  m.stored.drafts = { news: { body: "注销账号稿件", submissionPending: true } };
  m.stored.suspendedDrafts = [{ owner: "b", server: "http://127.0.0.1:8000", drafts: { proof: { title: "B 的草稿" } } }];
  await m.page.closeAccount();
  assert.equal(m.stored.token, null);
  assert.deepEqual(m.stored.drafts, {});
  assert.equal(m.stored.suspendedDrafts.length, 1);
  assert.equal(m.stored.suspendedDrafts[0].owner, "b");
  assert.equal(m.stored.suspendedDrafts[0].drafts.proof.title, "B 的草稿");
});

test("server-revoked session clears stale private data without affecting a new account", async () => {
  for (const revokedAt of ["/me/posts", "/me/reputation", "/me/notifications", "/me"]) {
    const mounted = mount((options) => {
      if (options.url.endsWith(revokedAt)) return { __status: 401 };
      if (options.url.endsWith("/me/posts")) return { topics: [{ title: "private" }], replies: [] };
      if (options.url.endsWith("/me/reputation")) return { entries: [] };
      if (options.url.endsWith("/me/notifications")) return { items: [] };
      return { nickname: "Alice", researchAreas: [] };
    });
    mounted.stored.drafts = { proof: { title: "private draft" } };
    mounted.page.data.topics = [{ title: "old private" }];
    await mounted.page.refresh();
    assert.equal(mounted.stored.token, null, revokedAt);
    assert.deepEqual(mounted.stored.drafts, {}, revokedAt);
    assert.equal(mounted.stored.suspendedDrafts[0].owner, "a", revokedAt);
    assert.equal(mounted.stored.suspendedDrafts[0].drafts.proof.title, "private draft", revokedAt);
    assert.deepEqual(mounted.page.data.topics, [], revokedAt);
    assert.equal(mounted.page.data.signedIn, false, revokedAt);
    assert.match(mounted.page.data.message, /登录.*失效/, revokedAt);
  }
});

test("a stale 401 cannot clear a newly signed-in account", async () => {
  let finish;
  const mounted = mount((options) => options.url.endsWith("/me/posts")
    ? new Promise((resolve) => { finish = resolve; }) : otherResponses(options.url));
  const refresh = mounted.page.refresh();
  mounted.stored = sessionB();
  finish({ __status: 401 });
  await refresh;
  assert.equal(mounted.stored.token, "session-b");
  assert.equal(mounted.stored.drafts.proof.title, "B draft");
});

test("401 preserves the latest draft written while refresh was in flight", async () => {
  let finish;
  const mounted = mount((options) => options.url.endsWith("/me/posts")
    ? new Promise((resolve) => { finish = resolve; }) : otherResponses(options.url));
  mounted.stored.drafts = { proof: { title: "旧草稿" } };
  const pending = mounted.page.refresh();
  mounted.stored.drafts.proof.title = "刚刚修改的草稿";
  finish({ __status: 401 });
  await pending;
  assert.equal(mounted.stored.suspendedDrafts[0].drafts.proof.title, "刚刚修改的草稿");
});

test("ordinary network failure does not discard the account or draft", async () => {
  const mounted = mount(() => { throw new Error("offline"); });
  mounted.stored.drafts = { proof: { title: "保留" } };
  await mounted.page.refresh();
  assert.equal(mounted.stored.token, "session-a");
  assert.equal(mounted.stored.drafts.proof.title, "保留");
});

test("a permission error is not treated as an expired login", async () => {
  const mounted = mount(() => ({ __status: 403 }));
  mounted.stored.drafts = { proof: { title: "保留" } };
  await mounted.page.refresh();
  assert.equal(mounted.stored.token, "session-a");
  assert.equal(mounted.stored.drafts.proof.title, "保留");
});

test("expired session without drafts offers no draft recovery", async () => {
  const mounted = mount(() => ({ __status: 401 }));
  await mounted.page.refresh();
  assert.equal(mounted.stored.suspendedDrafts, undefined);
  assert.equal(mounted.page.data.hasSuspendedDrafts, false);
});

test("discarding a suspended draft requires confirmation and respects account changes", async () => {
  const mounted = mount(() => ({ __status: 401 }));
  mounted.stored.drafts = { proof: { title: "待确认草稿" } };
  await mounted.page.refresh();
  assert.equal(mounted.page.data.hasSuspendedDrafts, true);
  let modal;
  global.wx.showModal = (options) => { modal = options; };
  mounted.page.discardSuspendedDrafts();
  modal.success({ confirm: false });
  assert.ok(mounted.stored.suspendedDrafts);
  mounted.page.discardSuspendedDrafts();
  const oldModal = modal;
  mounted.stored = sessionB();
  oldModal.success({ confirm: true });
  assert.equal(mounted.stored.drafts.proof.title, "B draft");

  const again = mount(() => ({ __status: 401 }));
  again.stored.drafts = { proof: { title: "待确认草稿" } };
  await again.page.refresh();
  global.wx.showModal = (options) => { modal = options; };
  again.page.discardSuspendedDrafts();
  modal.success({ confirm: true });
  assert.equal(again.stored.suspendedDrafts, undefined);
  assert.equal(again.page.data.hasSuspendedDrafts, false);
});

test("a delayed logout cannot erase the next account session", async () => {
  let finishLogout;
  const mounted = mount(() => new Promise((resolve) => { finishLogout = resolve; }));
  const logout = mounted.page.logout();
  mounted.stored = sessionB();
  finishLogout({ accountClosed: false });
  await logout;
  assert.equal(mounted.stored.token, "session-b");
  assert.equal(mounted.stored.drafts.proof.title, "B draft");
});

test("a delayed closure cannot erase the next account session", async () => {
  let finishClosure;
  const mounted = mount(() => new Promise((resolve) => { finishClosure = resolve; }));
  const closure = mounted.page.closeAccount();
  mounted.stored = sessionB();
  finishClosure({ closureId: "closure-a" });
  await closure;
  assert.equal(mounted.stored.token, "session-b");
  assert.equal(mounted.stored.drafts.proof.title, "B draft");
});

test("duplicate appeal keeps the new reason and makes clear it was not submitted", async () => {
  const mounted = mount((options) => options.url.endsWith('/me/appeals')
    ? { appealId: 'apl-1', state: 'open', duplicate: true } : otherResponses(options.url));
  mounted.page.data.decisionId = 'decision-1';
  mounted.page.data.reason = '本次新增的合成理由';
  await mounted.page.appeal();
  assert.match(mounted.page.data.message, /已有申诉/);
  assert.match(mounted.page.data.message, /未另行提交/);
  assert.match(mounted.page.data.appealMessage, /未另行提交/);
  assert.equal(mounted.page.data.reason, '本次新增的合成理由');
  mounted.page.editReason({ detail: { value: '修改后的理由' } });
  assert.equal(mounted.page.data.appealMessage, '');
  assert.equal(mounted.page.data.message, '');
});

test("a successful appeal message survives refresh and concurrent taps send once", async () => {
  let finish;
  const mounted = mount((options) => {
    if (options.url.endsWith('/me/appeals')) return new Promise((resolve) => { finish = resolve; });
    if (options.url.endsWith('/me/posts')) return { topics: [], replies: [] };
    return otherResponses(options.url);
  });
  mounted.page.data.decisionId = 'decision-1';
  mounted.page.data.reason = '合成理由';
  const first = mounted.page.appeal();
  const second = mounted.page.appeal();
  assert.equal(mounted.requests.filter((x) => x.url.endsWith('/me/appeals')).length, 1);
  finish({ appealId: 'apl-1', state: 'open', duplicate: false });
  await Promise.all([first, second]);
  assert.match(mounted.page.data.message, /申诉 apl-1 已交给另一位站务/);
  assert.equal(mounted.page.data.reason, '合成理由');
});

test("an incomplete appeal receipt is not presented as confirmed", async () => {
  const mounted = mount(() => ({ appealId: 'apl-1' }));
  mounted.page.data.decisionId = 'decision-1';
  mounted.page.data.reason = '尚需核对的理由';
  await mounted.page.appeal();
  assert.match(mounted.page.data.message, /未确认/);
  assert.equal(mounted.page.data.reason, '尚需核对的理由');
});

test("edits made while an appeal is in flight are not claimed as submitted", async () => {
  let finish;
  const mounted = mount((options) => {
    if (options.url.endsWith('/me/appeals')) return new Promise((resolve) => { finish = resolve; });
    if (options.url.endsWith('/me/posts')) return { topics: [], replies: [] };
    return otherResponses(options.url);
  });
  mounted.page.data.decisionId = 'decision-1';
  mounted.page.data.reason = '先前理由';
  const pending = mounted.page.appeal();
  mounted.page.data.reason = '后来修改的理由';
  finish({ appealId: 'apl-1', state: 'open', duplicate: false });
  await pending;
  assert.match(mounted.page.data.message, /当前修改未提交/);
  assert.equal(mounted.page.data.reason, '后来修改的理由');
});

test("an old appeal result cannot replace the new account message", async () => {
  let finish;
  const mounted = mount((options) => options.url.endsWith('/me/appeals')
    ? new Promise((resolve) => { finish = resolve; }) : otherResponses(options.url));
  mounted.page.data.decisionId = 'decision-a';
  mounted.page.data.reason = '上一账号的理由';
  const pending = mounted.page.appeal();
  mounted.stored = sessionB();
  mounted.page.displayOwner = 'http://127.0.0.1:8000\u0000b';
  mounted.page.setData({ message: '新账号当前状态', reason: '', appealSending: false });
  finish({ appealId: 'apl-a', state: 'open', duplicate: true });
  await pending;
  assert.equal(mounted.page.data.message, '新账号当前状态');
  assert.equal(mounted.page.data.reason, '');
});

test("a lost appeal response is uncertain and keeps the reason", async () => {
  for (const reply of [() => Promise.reject(new Error('network')), () => ({ __status: 503 })]) {
    const mounted = mount(reply);
    mounted.page.data.decisionId = 'decision-a';
    mounted.page.data.reason = '网络中断时的理由';
    await mounted.page.appeal();
    assert.match(mounted.page.data.message, /未确认/);
    assert.match(mounted.page.data.appealMessage, /未确认/);
    assert.equal(mounted.page.data.reason, '网络中断时的理由');
  }
});
