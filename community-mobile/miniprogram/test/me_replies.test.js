const assert = require("node:assert/strict");
const test = require("node:test");

let definition;
let openedUrl = "";
global.Page = (page) => { definition = page; };
global.getApp = () => ({ globalData: { apiBase: "http://127.0.0.1:8000" } });
global.wx = {
  getStorageSync() { return JSON.stringify({ token: "session-a", server: "http://127.0.0.1:8000", generation: 1, user: { forumUserId: "a" }, drafts: {} }); },
  setStorageSync() {},
  navigateTo(options) { openedUrl = options.url; }
};
const modulePath = require.resolve("../pages/me/index");
delete require.cache[modulePath];
require(modulePath);
const page = Object.assign({}, definition, {
  displayOwner: "http://127.0.0.1:8000\u0000a",
  data: { ...definition.data },
  setData(next) { Object.assign(this.data, next); }
});

test("my reply opens its original topic and floor", () => {
  definition.openReply.call(page, {
    currentTarget: { dataset: { topic: "102", post: "3" } }
  });
  assert.equal(openedUrl, "/pages/discussion/detail?topicId=102&postNumber=3");
});

test("my reply rejects an invalid floor target", () => {
  openedUrl = "";
  definition.openReply.call(page, {
    currentTarget: { dataset: { topic: "invalid", post: "3" } }
  });
  assert.equal(openedUrl, "");
  assert.equal(page.data.message, "这条回复暂时无法定位，请刷新本人发布列表。");
});


test('only an explicitly public own topic opens its first floor', () => {
  page.data.topics = [
    { topicId: 102, state: 'published', publiclyListed: true },
    { topicId: 103, state: 'published', publiclyListed: false },
    { topicId: 104, state: 'pending', publiclyListed: true }
  ];
  openedUrl = '';
  definition.openTopic.call(page, { currentTarget: { dataset: { topic: '102' } } });
  assert.equal(openedUrl, '/pages/discussion/detail?topicId=102&postNumber=1');
  for (const id of ['103', '104', '105', '9007199254740992']) {
    openedUrl = '';
    definition.openTopic.call(page, { currentTarget: { dataset: { topic: id } } });
    assert.equal(openedUrl, '');
  }
});


test('my topic status differentiates public, hidden, pending and incomplete legacy results', async () => {
  const previous = global.wx.request;
  global.wx.request = options => {
    let data = {};
    if (options.url.endsWith('/api/v1/me/posts')) data = { topics: [
      { topicId: 1, state: 'published', publiclyListed: true },
      { topicId: 2, state: 'published', publiclyListed: false },
      { topicId: 3, state: 'pending', publiclyListed: false },
      { topicId: 4, state: 'published' },
      { topicId: 5, state: 'needs_revision' },
      { topicId: 6, state: 'withdrawn' }
    ], replies: [] };
    else if (options.url.endsWith('/api/v1/me/reputation')) data = { entries: [] };
    else if (options.url.endsWith('/api/v1/me/notifications')) data = { items: [] };
    options.success({ statusCode: 200, data });
  };
  try {
    await page.refresh();
    assert.deepEqual(page.data.topics.map(t => t.stateLabel), ['已公开','未公开','待审','公开状态待核对','退回待修订','已撤下']);
  } finally { global.wx.request = previous; }
});


test('an old topic tap after leaving the account page cannot navigate', () => {
  page.data.topics = [{ topicId: 102, state: 'published', publiclyListed: true }];
  page.noticeVisible = false;
  openedUrl = '';
  definition.openTopic.call(page, { currentTarget: { dataset: { topic: '102' } } });
  assert.equal(openedUrl, '');
  page.noticeVisible = true;
});


test('a malformed posts response displays an error instead of crashing or showing stale topics', async () => {
  global.wx.request = options => options.success({statusCode: 200,
    data: options.url.endsWith('/api/v1/me/posts') ? {topics: [null], replies: []} : {items: [], entries: []}});
  page.data.topics = [{topicId: 102, stateLabel: '已公开'}];
  try {
    await page.refresh();
    assert.equal(page.data.postsState, 'error');
    assert.deepEqual(page.data.topics, []);
  } finally { delete global.wx.request; }
});
