const test = require('node:test');
const assert = require('node:assert/strict');

const cases = [
  {
    name: 'discussion', module: '../pages/discussion/detail', query: { topicId: '102', postNumber: '3' },
    data: { topic: { title: '合成旧讨论' }, targetState: 'visible', targetPostNumber: 3,
      posts: [{ postNumber: 3, postId: 3, sourceMarkdown: '旧楼层', author: { nickname: '测试' } }], problemUids: [] },
    content: (page) => page.data.title, share: true
  },
  { name: 'problem', module: '../pages/problems/detail', query: { uid: 'Q-A' },
    data: { problemUid: 'Q-A', title: '合成旧问题', sources: [], discussions: [] }, content: (page) => page.data.item, share: true },
  { name: 'news', module: '../pages/news/detail', query: { slug: 'news-demo-01' },
    data: { slug: 'news-demo-01', title: '合成旧新闻', problemUids: [] }, content: (page) => page.data.item, share: true },
  { name: 'source', module: '../pages/source/index', query: { id: 'source-01' },
    data: { id: 'source-01', title: '合成旧来源' }, content: (page) => page.data.source }
];

function mount(spec) {
  let definition;
  const requests = [];
  const scrolls = [];
  const app = { globalData: { apiBase: 'http://local', useFixture: false } };
  global.getApp = () => app;
  global.getCurrentPages = () => [{}, {}];
  global.Page = (value) => { definition = value; };
  global.wx = {
    getStorageSync() { return ''; },
    request(options) {
      if (options.url.includes('/published-problems?')) { options.success({ statusCode: 404, data: {} }); return; }
      requests.push(options);
    },
    pageScrollTo(options) { scrolls.push(options); }
  };
  const modulePath = require.resolve(spec.module);
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    setData(value, done) { Object.assign(this.data, value); if (done) done(); }
  });
  return { page, requests, scrolls, app };
}

for (const spec of cases) {
  test(`${spec.name} revalidates after return and never revives withdrawn content`, async () => {
    const { page, requests, scrolls } = mount(spec);
    const first = page.onLoad(spec.query);
    page.onShow();
    assert.equal(requests.length, 1);
    requests[0].success({ statusCode: 200, data: spec.data });
    await first;
    assert.ok(spec.content(page));
    if (spec.name === 'discussion') assert.equal(scrolls[0].selector, '#post-3');
    page.onHide();
    const returned = page.onShow();
    assert.equal(spec.content(page) || null, null);
    if (spec.share) assert.doesNotMatch(page.onShareAppMessage().title, /合成旧/);
    requests[1].success({ statusCode: 404, data: { error: { message: '内容已撤下。' } } });
    await returned;
    assert.equal(spec.content(page) || null, null);
    if (spec.share) assert.doesNotMatch(page.onShareAppMessage().title, /合成旧/);
  });

  test(`${spec.name} drops a response from before leaving`, async () => {
    const { page, requests } = mount(spec);
    const old = page.onLoad(spec.query);
    page.onShow();
    page.onHide();
    const current = page.onShow();
    requests[1].success({ statusCode: 404, data: { error: { message: '内容已撤下。' } } });
    await current;
    requests[0].success({ statusCode: 200, data: spec.data });
    await old;
    assert.equal(spec.content(page) || null, null);
  });
}

test('invalid discussion numbers do not fall back to a different floor', async () => {
  const spec = cases[0];
  for (const topicId of ['0', '-1', '1.5', '9007199254740992', 'bad']) {
    const { page, requests } = mount(spec);
    await page.onLoad({ topicId, postNumber: '3' });
    assert.equal(requests.length, 0);
    assert.equal(page.data.title, '');
    assert.match(page.data.message, /链接/);
  }
});

for (const spec of cases) {
  test(`${spec.name} rejects a missing target instead of opening a demo object`, async () => {
    const { page, requests } = mount(spec);
    const loading = page.onLoad({});
    assert.equal(requests.length, 0);
    await loading;
    assert.equal(spec.content(page) || null, null);
    assert.match(page.data.message, /链接/);
  });
}
