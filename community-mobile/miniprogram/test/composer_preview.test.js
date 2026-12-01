const assert = require("node:assert/strict");
const test = require("node:test");

function mount() {
  let definition;
  let stored = { token: "a", server: "http://127.0.0.1:8000", generation: 1, user: { forumUserId: "a" }, drafts: {} };
  const requests = [];
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { apiBase: "http://127.0.0.1:8000" } });
  global.wx = {
    getStorageSync: () => JSON.stringify(stored),
    setStorageSync: (_, value) => { stored = JSON.parse(value); },
    request: (options) => requests.push(options)
  };
  const modulePath = require.resolve("../pages/composer/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    setData(next) { Object.assign(this.data, next); }
  });
  page.onLoad({ mode: "proof" });
  return { page, requests, setSession(value) { stored = value; } };
}

const response = { blocks: [{ type: "paragraph", inlines: [{ type: "text", text: "草稿" }] }] };
const edit = (page, value) => page.edit({ currentTarget: { dataset: { field: "sourceMarkdown" } }, detail: { value } });

test("preview uses server blocks without publishing", async () => {
  const { page, requests } = mount();
  edit(page, "草稿");
  const pending = page.preview();
  assert.equal(requests[0].url, "http://127.0.0.1:8000/api/v1/content/preview");
  assert.equal(requests[0].method, "POST");
  assert.deepEqual(requests[0].data, { sourceMarkdown: "草稿" });
  requests[0].success({ statusCode: 200, data: response });
  await pending;
  assert.equal(page.data.previewBlocks[0].text, "草稿");
  assert.equal(page.data.sourceMarkdown, "草稿");
  assert.equal(requests.length, 1);
});

test("edited or hidden draft ignores an old preview response", async () => {
  for (const hide of [false, true]) {
    const { page, requests } = mount();
    edit(page, "草稿");
    const pending = page.preview();
    if (hide) page.onHide(); else edit(page, "新草稿");
    requests[0].success({ statusCode: 200, data: response });
    await pending;
    assert.equal(page.data.previewBlocks, null);
  }
});

test("account change and malformed responses never show an old preview", async () => {
  const mounted = mount();
  edit(mounted.page, "草稿");
  const pending = mounted.page.preview();
  mounted.setSession({ token: "b", server: "http://127.0.0.1:8000", generation: 2, user: { forumUserId: "b" }, drafts: {} });
  mounted.page.onShow();
  mounted.requests[0].success({ statusCode: 200, data: response });
  await pending;
  assert.equal(mounted.page.data.previewBlocks, null);
  const another = mount();
  edit(another.page, "草稿");
  const bad = another.page.preview();
  another.requests[0].success({ statusCode: 200, data: { blocks: [{ type: "unknown" }] } });
  await bad;
  assert.equal(another.page.data.previewBlocks, null);
  assert.match(another.page.data.previewStatus, /暂不可用/);
  assert.equal(another.page.data.sourceMarkdown, "草稿");
});
