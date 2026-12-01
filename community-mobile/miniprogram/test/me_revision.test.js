const assert = require("node:assert/strict");
const test = require("node:test");

test("revision preserves the returned body and refuses to open when it is missing", () => {
  let definition;
  let stored = {
    token: "session-a", server: "http://127.0.0.1:8000",
    user: { forumUserId: "user-a", handle: "lin-an", emailVerified: true },
    generation: 1,
    drafts: {}
  };
  let openedUrl = "";
  global.getApp = () => ({ globalData: { apiBase: "http://127.0.0.1:8000" } });
  global.Page = (page) => { definition = page; };
  global.wx = {
    getStorageSync(key) {
      return key === "community.session" ? JSON.stringify(stored) : "";
    },
    setStorageSync(key, value) {
      if (key === "community.session") stored = JSON.parse(value);
    },
    navigateTo(options) {
      openedUrl = options.url;
    }
  };
  const modulePath = require.resolve("../pages/me/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    displayOwner: "http://127.0.0.1:8000\u0000user-a",
    data: {
      ...definition.data,
      topics: [{
        topicId: 117,
        title: "退回的证明",
        state: "needs_revision",
        version: 2,
        sourceMarkdown: "原证明正文和公式 $x^2+y^2$。"
      }]
    },
    setData(next) {
      Object.assign(this.data, next);
    }
  });

  definition.revise.call(page, { currentTarget: { dataset: { id: "117", version: "2" } } });

  assert.equal(openedUrl, "/pages/composer/index?mode=revise&topicId=117&expectedVersion=2");
  assert.deepEqual(stored.drafts.revise, {
    topicId: 117,
    expectedVersion: 2,
    sourceMarkdown: "原证明正文和公式 $x^2+y^2$。",
    submissionPending: false
  });

  delete page.data.topics[0].sourceMarkdown;
  openedUrl = "";
  definition.revise.call(page, { currentTarget: { dataset: { id: "117", version: "2" } } });

  assert.equal(openedUrl, "");
  assert.equal(page.data.message, "这份退回稿的正文或版本暂时无法读取，请刷新本人发布列表后重试。");
  assert.deepEqual(stored.drafts.revise, {
    topicId: 117,
    expectedVersion: 2,
    sourceMarkdown: "原证明正文和公式 $x^2+y^2$。",
    submissionPending: false
  });
});


function mountRevision(draft, topics = [{ topicId: 117, state: 'needs_revision', version: 2, sourceMarkdown: '服务端正文' }]) {
  let definition;
  let stored = { token: 'token-a', server: 'http://127.0.0.1:8000', generation: 1,
    user: { forumUserId: 'user-a', emailVerified: true }, drafts: { revise: draft } };
  let server = 'http://127.0.0.1:8000';
  const navigation = [], dialogs = [];
  global.Page = value => { definition = value; };
  global.getApp = () => ({ globalData: { apiBase: server } });
  global.wx = { getStorageSync: () => JSON.stringify(stored), setStorageSync: (_, value) => { stored = JSON.parse(value); },
    navigateTo: value => navigation.push(value.url), showModal: value => dialogs.push(value) };
  const modulePath = require.resolve('../pages/me/index'); delete require.cache[modulePath]; require(modulePath);
  const page = Object.assign({}, definition, { displayOwner: 'http://127.0.0.1:8000\u0000user-a',
    noticeVisible: true, data: { ...definition.data, topics }, setData(next) { Object.assign(this.data, next); } });
  return { page, navigation, dialogs, get stored() { return stored; }, set stored(v) { stored = v; }, set server(v) { server = v; } };
}
const revise = (page, id = 117) => page.revise({ currentTarget: { dataset: { id: String(id) } } });

test('reopening a returned topic never overwrites an edited or pending revision', () => {
  for (const pending of [false, true]) {
    const draft = { topicId: 117, expectedVersion: 2, sourceMarkdown: '本人修订', intentId: 'revision-pending', submissionPending: pending };
    const m = mountRevision(draft); revise(m.page);
    assert.deepEqual(m.stored.drafts.revise, draft);
    assert.equal(m.navigation[0], '/pages/composer/index?mode=revise&topicId=117&expectedVersion=2');
  }
});

test('another returned topic cannot overwrite the saved revision', () => {
  const draft = { topicId: 117, expectedVersion: 2, sourceMarkdown: '未完成修订', intentId: 'revision-existing' };
  const m = mountRevision(draft, [{ topicId: 118, state: 'needs_revision', version: 3, sourceMarkdown: '其他稿' }]);
  revise(m.page, 118);
  assert.deepEqual(m.stored.drafts.revise, draft);
  assert.equal(m.navigation.length, 0);
  assert.match(m.page.data.message, /修订草稿/);
});

test('a pending revision remains accessible when the server list no longer shows a returned topic', () => {
  const draft = { topicId: 117, expectedVersion: 2, sourceMarkdown: '待确认修订', intentId: 'revision-pending', submissionPending: true };
  const m = mountRevision(draft, []);
  m.page.resumeRevision();
  assert.deepEqual(m.stored.drafts.revise, draft);
  assert.equal(m.navigation[0], '/pages/composer/index?mode=revise&topicId=117&expectedVersion=2');
});

test('only an unchanged nonpending revision can be discarded after confirmation', () => {
  for (const change of ['cancel', 'draft', 'account', 'server', 'hidden', 'pending', 'confirm']) {
    const draft = { topicId: 117, expectedVersion: 2, sourceMarkdown: '本人草稿', submissionPending: change === 'pending' };
    const m = mountRevision(draft); m.page.discardRevision();
    if (change === 'pending') { assert.equal(m.dialogs.length, 0); assert.deepEqual(m.stored.drafts.revise, draft); continue; }
    assert.equal(m.dialogs.length, 1);
    if (change === 'draft') m.stored.drafts.revise = { ...draft, sourceMarkdown: '新内容' };
    if (change === 'account') m.stored = { token: 'token-b', server: 'http://127.0.0.1:8000', generation: 2, user: { forumUserId: 'user-b' }, drafts: { revise: { sourceMarkdown: '其他用户' } } };
    if (change === 'server') m.server = 'http://127.0.0.1:8001';
    if (change === 'hidden') m.page.onHide();
    m.dialogs[0].success({ confirm: change !== 'cancel' });
    if (change === 'confirm') assert.deepEqual(m.stored.drafts.revise, {});
    else assert.notDeepEqual(m.stored.drafts.revise, {});
  }
});

test('storage failure prevents replacing or discarding a revision', () => {
  const m = mountRevision({});
  global.wx.setStorageSync = () => { throw new Error('storage full'); };
  revise(m.page);
  assert.equal(m.navigation.length, 0);
  assert.match(m.page.data.message, /保存/);
  m.stored.drafts.revise = { topicId: 117, expectedVersion: 2, sourceMarkdown: '保留' };
  m.page.discardRevision(); m.dialogs[0].success({ confirm: true });
  assert.equal(m.stored.drafts.revise.sourceMarkdown, '保留');
  assert.match(m.page.data.message, /保存|清除/);
});
