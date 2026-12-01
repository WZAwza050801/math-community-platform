const test = require("node:test");
const assert = require("node:assert/strict");
const { shareCard } = require("../utils/client");

function mountPage(modulePath, stack = [{}]) {
  let definition;
  const navigation = [];
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { useFixture: true } });
  global.getCurrentPages = () => stack;
  global.wx = { switchTab(options) { navigation.push(options); } };
  const resolved = require.resolve(modulePath);
  delete require.cache[resolved];
  require(resolved);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    setData(next) { Object.assign(this.data, next); }
  });
  return { definition, page, navigation };
}

test("public news, floor, and problem shares use registered routes and cold starts return to news", async () => {
  const cases = [
    {
      modulePath: "../pages/news/detail",
      query: { slug: "news-demo-01" },
      expectedPath: "/pages/news/detail?slug=news-demo-01"
    },
    {
      modulePath: "../pages/discussion/detail",
      query: { topicId: "102", postNumber: "3" },
      expectedPath: "/pages/discussion/detail?topicId=102&postNumber=3"
    },
    {
      modulePath: "../pages/problems/detail",
      query: { uid: "Q-A" },
      expectedPath: "/pages/problems/detail?uid=Q-A"
    }
  ];

  for (const item of cases) {
    const mounted = mountPage(item.modulePath);
    await mounted.definition.onLoad.call(mounted.page, item.query);
    assert.equal(mounted.page.data.showNewsFallback, true);
    const stateBeforeShare = JSON.stringify(mounted.page.data);
    const payload = mounted.definition.onShareAppMessage.call(mounted.page, { from: "menu" });
    assert.equal(payload.path, item.expectedPath);
    assert.equal(JSON.stringify(mounted.page.data), stateBeforeShare);
    assert.equal(JSON.stringify(payload).includes("token"), false);
    mounted.definition.goNews.call(mounted.page);
    assert.deepEqual(mounted.navigation, [{ url: "/pages/news/index" }]);
  }

  const nested = mountPage("../pages/news/detail", [{}, {}]);
  await nested.definition.onLoad.call(nested.page, { slug: "news-demo-01" });
  assert.equal(nested.page.data.showNewsFallback, false);
});

test("withdrawn or unknown floors do not reuse an old share preview", async () => {
  const mounted = mountPage("../pages/discussion/detail");
  await mounted.definition.onLoad.call(mounted.page, { topicId: "102", postNumber: "999" });
  const payload = mounted.definition.onShareAppMessage.call(mounted.page, { from: "menu" });

  assert.equal(payload.title, "数学社区讨论");
  assert.equal(payload.path, "/pages/discussion/detail?topicId=102&postNumber=999");
  assert.equal(JSON.stringify(payload).includes("仍需紧性假设"), false);
});

test("share targets reject private objects and unsafe identifiers", () => {
  assert.equal(shareCard({ kind: "reputation", id: "user-a", token: "secret" }), null);
  assert.equal(shareCard({ kind: "draft", title: "私有草稿" }), null);
  assert.equal(shareCard({ kind: "appeal", reason: "私有申诉" }), null);
  assert.equal(shareCard({ kind: "discussion", topicId: "102&token=secret", postNumber: 3 }), null);
  assert.equal(shareCard({ kind: "problem", problemUid: "Q-A&token=secret" }), null);
  assert.equal(shareCard({ kind: "news", slug: "news-demo-01?token=secret" }), null);
});
