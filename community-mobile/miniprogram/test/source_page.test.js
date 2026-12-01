const test = require("node:test");
const assert = require("node:assert/strict");

function mountSourcePage({ stack, source }) {
  const requests = [];
  const navigation = [];
  const redirects = [];
  let definition;
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { useFixture: false, apiBase: "http://127.0.0.1:8000" } });
  global.getCurrentPages = () => stack;
  global.wx = {
    getStorageSync: () => "",
    request(options) {
      requests.push(options.url);
      options.success({ statusCode: 200, data: source });
    },
    navigateBack(options) { navigation.push({ type: "back", ...options }); },
    redirectTo(options) { redirects.push(options); navigation.push({ type: "redirect", url: options.url }); },
    switchTab(options) { navigation.push({ type: "tab", ...options }); }
  };
  const modulePath = require.resolve("../pages/source/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    setData(next) { Object.assign(this.data, next); }
  });
  return { definition, page, requests, navigation, redirects };
}

test("source detail uses live API and opens its target when no matching floor is in the stack", async () => {
  const source = { id: "source-01", title: "合成讲义", locator: "第 2 节", problemUid: "Q-A", href: "https://example.test/paper", note: "来源说明未提供。" };
  const current = {};
  const mounted = mountSourcePage({ stack: [{}, current], source });
  await mounted.definition.onLoad.call(mounted.page, { id: "source-01", topicId: "102", postNumber: "3" });

  assert.deepEqual(mounted.requests, ["http://127.0.0.1:8000/api/v1/sources/source-01"]);
  assert.equal(mounted.page.data.source.title, "合成讲义");
  assert.equal(mounted.page.data.source.href, "https://example.test/paper");
  mounted.definition.back.call(mounted.page);
  assert.deepEqual(mounted.navigation, [{ type: "redirect", url: "/pages/discussion/detail?topicId=102&postNumber=3" }]);
});

test("source from a later floor returns to that floor even when the discussion opened at floor 1", async () => {
  const source = { id: "source-01", title: "合成讲义", locator: "第 2 节", problemUid: "Q-A" };
  const discussion = { route: "pages/discussion/detail", topicId: 102, postNumber: 1 };
  const mounted = mountSourcePage({ stack: [{ route: "pages/news/index" }, discussion, {}, {}], source });
  await mounted.definition.onLoad.call(mounted.page, { id: "source-01", topicId: "102", postNumber: "3" });
  mounted.definition.back.call(mounted.page);
  assert.deepEqual(mounted.navigation, [{ type: "redirect", url: "/pages/discussion/detail?topicId=102&postNumber=3" }]);
});

test("a failed return to the floor offers retry and ignores errors after leaving", async () => {
  const source = { id: "source-01", title: "合成讲义", locator: "第 2 节", problemUid: "Q-A" };
  const mounted = mountSourcePage({ stack: [{}, {}], source });
  await mounted.definition.onLoad.call(mounted.page, { id: "source-01", topicId: "102", postNumber: "3" });
  mounted.definition.back.call(mounted.page);
  mounted.redirects[0].fail();
  assert.equal(mounted.page.data.returnError, "无法返回该楼，请重试。");
  mounted.definition.back.call(mounted.page);
  assert.equal(mounted.page.data.returnError, "");
  mounted.page.onHide();
  mounted.redirects[1].fail();
  assert.equal(mounted.page.data.returnError, "");
});

test("invalid floor context never generates an unsafe discussion route", async () => {
  const source = { id: "source-01", title: "合成讲义", locator: "第 2 节", problemUid: "Q-A" };
  for (const postNumber of ["-1", "1.5", "1e2", "0x10", "9007199254740992"]) {
    const mounted = mountSourcePage({ stack: [{}, {}], source });
    await mounted.definition.onLoad.call(mounted.page, { id: "source-01", topicId: "102", postNumber });
    assert.equal(mounted.page.data.returnPostNumber, null);
    mounted.definition.back.call(mounted.page);
    assert.deepEqual(mounted.navigation, [{ type: "back", delta: 1 }]);
  }
});

test("cold-start source return replaces the page with its associated floor", async () => {
  const source = { id: "source-01", title: "合成讲义", locator: "第 2 节", problemUid: "Q-A", note: "合成来源" };
  const mounted = mountSourcePage({ stack: [{}], source });
  await mounted.definition.onLoad.call(mounted.page, { id: "source-01", topicId: "102", postNumber: "3" });
  mounted.definition.back.call(mounted.page);

  assert.deepEqual(mounted.navigation, [{
    type: "redirect",
    url: "/pages/discussion/detail?topicId=102&postNumber=3"
  }]);
});

test("source return pops to the already-open matching floor", async () => {
  const source = { id: "source-01", title: "合成讲义", locator: "第 2 节", problemUid: "Q-A", note: "合成来源" };
  const discussion = { route: "pages/discussion/detail", query: { topicId: "102", postNumber: "3" } };
  const mounted = mountSourcePage({ stack: [{}, discussion, {}, {}], source });
  await mounted.definition.onLoad.call(mounted.page, { id: "source-01", topicId: "102", postNumber: "3" });
  mounted.definition.back.call(mounted.page);

  assert.deepEqual(mounted.navigation, [{ type: "back", delta: 2 }]);
});

test("source return recognizes the existing discussion's loaded floor", async () => {
  const source = { id: "source-01", title: "合成讲义", locator: "第 2 节", problemUid: "Q-A" };
  const discussion = { route: "pages/discussion/detail", topicId: 102, postNumber: 4 };
  const mounted = mountSourcePage({ stack: [{}, discussion, {}, {}], source });
  await mounted.definition.onLoad.call(mounted.page, { id: "source-01", topicId: "102", postNumber: "4" });
  mounted.definition.back.call(mounted.page);
  assert.deepEqual(mounted.navigation, [{ type: "back", delta: 2 }]);
});

test("problem source link preserves the associated discussion floor", () => {
  let definition;
  const navigation = [];
  global.Page = (page) => { definition = page; };
  global.wx = { navigateTo(options) { navigation.push(options); } };
  const modulePath = require.resolve("../pages/problems/detail");
  delete require.cache[modulePath];
  require(modulePath);
  definition.openSource.call({ data: { sourceId: "source-01", floorTopic: 102, floorPost: 3, returningToOrigin: true } });
  assert.deepEqual(navigation, [{
    url: "/pages/source/index?id=source-01&topicId=102&postNumber=3"
  }]);
});
