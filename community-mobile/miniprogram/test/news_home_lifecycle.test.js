const test = require('node:test');
const assert = require('node:assert/strict');

function mount() {
  let definition;
  const requests = [];
  const navigation = [];
  const app = { globalData: { apiBase: 'http://first', useFixture: false } };
  global.getApp = () => app;
  global.Page = (page) => { definition = page; };
  global.wx = {
    getStorageSync: () => '',
    request(options) { requests.push(options); },
    navigateTo(options) { navigation.push(options.url); }
  };
  const modulePath = require.resolve('../pages/news/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    setData(next) { Object.assign(this.data, next); }
  });
  return { page, requests, navigation, app };
}

const oldHome = { news: [{ slug: 'old-news', title: '旧新闻' }],
  topTopics: [{ id: 102, title: '旧讨论', communitySlug: 'number-theory' }], topicsState: 'ok' };
const freshHome = { news: [{ slug: 'new-news', title: '新新闻' }],
  topTopics: [{ id: 103, title: '新讨论', communitySlug: 'geometry' }], topicsState: 'ok' };
const event = (data) => ({ currentTarget: { dataset: data } });

test('returning home clears stale public content and rechecks withdrawals', async () => {
  const { page, requests, navigation } = mount();
  const first = page.onLoad();
  page.onShow();
  requests[0].success({ statusCode: 200, data: oldHome });
  await first;
  assert.equal(page.data.topics[0].id, 102);
  page.onHide();
  page.openTopic(event({ id: 102 }));
  const refresh = page.onShow();
  assert.deepEqual(page.data.topics, []);
  assert.equal(page.data.topicsState, 'loading');
  page.openNews(event({ slug: 'old-news' }));
  requests[1].success({ statusCode: 200, data: { news: [], topTopics: [], topicsState: 'ok' } });
  await refresh;
  assert.equal(page.data.newsState, 'empty');
  assert.equal(page.data.topicsState, 'empty');
  page.openTopic(event({ id: 102 }));
  assert.deepEqual(navigation, []);
});

test('older requests cannot replace a newer successful retry', async () => {
  const { page, requests, navigation } = mount();
  const old = page.onLoad();
  page.onShow();
  const current = page.reload();
  requests[1].success({ statusCode: 200, data: freshHome });
  await current;
  requests[0].success({ statusCode: 200, data: oldHome });
  await old;
  assert.equal(page.data.news[0].slug, 'new-news');
  assert.equal(page.data.topics[0].id, 103);
  page.openTopic(event({ id: 102 }));
  page.openTopic(event({ id: 103 }));
  page.openCommunity(event({ slug: 'geometry' }));
  page.openNews(event({ slug: 'new-news' }));
  assert.deepEqual(navigation, [
    '/pages/discussion/detail?topicId=103&postNumber=1',
    '/pages/community/detail?slug=geometry',
    '/pages/news/detail?slug=new-news'
  ]);
});

test('a response from before leaving cannot replace the refreshed home', async () => {
  const { page, requests } = mount();
  const old = page.onLoad();
  page.onShow();
  page.onHide();
  const current = page.onShow();
  requests[1].success({ statusCode: 200, data: freshHome });
  await current;
  requests[0].success({ statusCode: 200, data: oldHome });
  await old;
  assert.equal(page.data.news[0].slug, 'new-news');
  assert.equal(page.data.topics[0].id, 103);
});

test('server and fixture changes never reuse or open the old home', async () => {
  const { page, requests, navigation, app } = mount();
  const old = page.onLoad();
  page.onShow();
  app.globalData.apiBase = 'http://second';
  requests[0].success({ statusCode: 200, data: oldHome });
  await old;
  assert.equal(page.data.newsState, 'error');
  assert.deepEqual(page.data.news, []);
  const current = page.reload();
  requests[1].success({ statusCode: 200, data: freshHome });
  await current;
  app.globalData.useFixture = true;
  page.openTopic(event({ id: 103 }));
  assert.deepEqual(navigation, []);
  page.onHide();
  await page.onShow();
  assert.notEqual(page.data.topics[0]?.title, '新讨论');
});

test('network failure clears old data and retry loads fresh public results', async () => {
  const { page, requests } = mount();
  const first = page.onLoad();
  page.onShow();
  requests[0].success({ statusCode: 200, data: oldHome });
  await first;
  const failed = page.reload();
  assert.equal(page.data.newsState, 'loading');
  requests[1].fail({ errMsg: 'offline' });
  await failed;
  assert.equal(page.data.newsState, 'error');
  assert.equal(page.data.topicsState, 'error');
  assert.deepEqual(page.data.news, []);
  const retry = page.reload();
  requests[2].success({ statusCode: 200, data: freshHome });
  await retry;
  assert.equal(page.data.news[0].slug, 'new-news');
  assert.equal(page.data.topics[0].id, 103);
});

test('malformed success is an error instead of an empty home', async () => {
  for (const payload of [{}, { news: [], topTopics: 'wrong' }, { news: null, topTopics: [] },
    { news: [null], topTopics: [] }, { news: [], topTopics: [], topicsState: 'unknown' }]) {
    const { page, requests } = mount();
    const loading = page.onLoad();
    page.onShow();
    requests[0].success({ statusCode: 200, data: payload });
    await loading;
    assert.equal(page.data.newsState, 'error');
    assert.equal(page.data.topicsState, 'error');
    assert.deepEqual(page.data.news, []);
  }
});

test('unavailable topics do not hide current news or keep old topic links', async () => {
  const { page, requests, navigation } = mount();
  const loading = page.onLoad();
  page.onShow();
  requests[0].success({ statusCode: 200, data: { ...oldHome, topicsState: 'unavailable' } });
  await loading;
  assert.equal(page.data.newsState, 'ok');
  assert.equal(page.data.topicsState, 'error');
  assert.deepEqual(page.data.topics, []);
  page.openNews(event({ slug: 'old-news' }));
  page.openTopic(event({ id: 102 }));
  assert.deepEqual(navigation, ['/pages/news/detail?slug=old-news']);
});
