const test = require('node:test');
const assert = require('node:assert/strict');

function mount() {
  let definition;
  const requests = [], navigations = [];
  const app = { globalData: { apiBase: 'http://local', useFixture: false } };
  global.getApp = () => app;
  global.Page = value => { definition = value; };
  global.wx = {
    getStorageSync: () => '',
    request: options => requests.push(options),
    navigateTo: options => navigations.push(options.url),
    navigateBack: () => {}
  };
  const modulePath = require.resolve('../pages/community/detail');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data },
    setData(value, done) { Object.assign(this.data, value); if (done) done(); } });
  return { page, requests, navigations, app };
}

const topic = (id, slug = 'number-theory') => ({ id, title: `讨论 ${id}`, communitySlug: slug, replyCount: 1 });
const response = (items = [], extras = {}) => ({ slug: 'number-theory', name: '数论', description: '合成专题',
  topicsState: 'ok', sort: 'activity', pinned: [topic(101)], items, nextCursor: null, ...extras });

test('type labels follow pinned and paginated topics, and disappear when the community is withdrawn', async () => {
  const { page, requests } = mount();
  const loaded = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([{ ...topic(102), topicKind: 'new_question' }],
    { pinned: [{ ...topic(101), topicKind: 'proof_attempt' }], nextCursor: 'next' }) });
  await loaded;
  assert.equal(page.data.pinned[0].topicKindLabel, '证明尝试');
  assert.equal(page.data.items[0].topicKindLabel, '新问题');
  const more = page.loadMore();
  requests[1].success({ statusCode: 200, data: response([{ ...topic(103), topicKind: 'future_kind' }],
    { pinned: [{ ...topic(101), topicKind: 'proof_attempt' }] }) });
  await more;
  assert.equal(page.data.items[1].topicKindLabel, '类型未识别');
  const refresh = page.reload();
  requests[2].success({ statusCode: 404, data: {} }); await refresh;
  assert.deepEqual(page.data.items, []); assert.deepEqual(page.data.pinned, []);
});

test('loads real community, pinned and regular discussions, and opens only a listed topic', async () => {
  const { page, requests, navigations } = mount();
  const loaded = page.onLoad({ slug: 'number-theory' }); page.onShow();
  assert.match(requests[0].url, /\/api\/v1\/communities\/number-theory$/);
  requests[0].success({ statusCode: 200, data: response([topic(102)]) }); await loaded;
  assert.equal(page.data.name, '数论'); assert.equal(page.data.state, 'ok');
  assert.deepEqual(page.data.pinned.map(x => x.id), [101]); assert.deepEqual(page.data.items.map(x => x.id), [102]);
  page.openTopic({ currentTarget: { dataset: { id: 999 } } }); assert.equal(navigations.length, 0);
  page.openTopic({ currentTarget: { dataset: { id: 102 } } });
  assert.equal(navigations[0], '/pages/discussion/detail?topicId=102&postNumber=1');
});

test('empty real community retains its correct name and allows a new proof', async () => {
  const { page, requests, navigations } = mount();
  const loaded = page.onLoad({ slug: 'empty-seminar' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([], { slug: 'empty-seminar', name: '空专题', pinned: [] }) }); await loaded;
  assert.equal(page.data.state, 'empty'); assert.equal(page.data.name, '空专题');
  page.compose(); assert.equal(navigations[0], '/pages/composer/index?mode=proof&communityId=empty-seminar');
});

test('unavailable forum, invalid result and missing community never fabricate an empty list', async () => {
  for (const result of [
    { statusCode: 200, data: response([], { topicsState: 'unavailable', pinned: [] }) },
    { statusCode: 200, data: response([topic(102, 'other')]) },
    { statusCode: 404, data: { error: { message: '专题已撤下' } } }
  ]) {
    const { page, requests, navigations } = mount();
    const loaded = page.onLoad({ slug: 'number-theory' }); page.onShow(); requests[0].success(result); await loaded;
    assert.equal(page.data.state, 'error'); assert.deepEqual(page.data.items, []);
    page.compose(); assert.deepEqual(navigations, []);
  }
});

test('return and delayed responses cannot expose withdrawn or other-server discussions', async () => {
  const { page, requests, navigations, app } = mount();
  const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  page.onHide(); const refreshed = page.onShow();
  requests[1].success({ statusCode: 404, data: { error: { message: '专题已撤下' } } }); await refreshed;
  requests[0].success({ statusCode: 200, data: response([topic(102)]) }); await first;
  assert.equal(page.data.state, 'error'); assert.deepEqual(page.data.items, []);
  const again = page.reload(); app.globalData.apiBase = 'http://other';
  requests[2].success({ statusCode: 200, data: response([topic(102)]) }); await again;
  assert.equal(page.data.state, 'error'); assert.deepEqual(page.data.items, []);
  page.openTopic({ currentTarget: { dataset: { id: 102 } } }); assert.deepEqual(navigations, []);
});

test('pagination deduplicates, stops repeated cursors and handles expired snapshots', async () => {
  const { page, requests } = mount();
  const loaded = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)], { nextCursor: 'next-1' }) }); await loaded;
  const more = page.loadMore(); assert.match(requests[1].url, /cursor=next-1/);
  requests[1].success({ statusCode: 200, data: response([topic(102), topic(103)], { nextCursor: 'next-1' }) }); await more;
  assert.deepEqual(page.data.items.map(x => x.id), [102, 103]); assert.equal(page.data.nextCursor, null);
  assert.match(page.data.moreError, /分页异常/);
  const refreshed = page.reload(); requests[2].success({ statusCode: 200, data: response([topic(102)], { nextCursor: 'next-2' }) }); await refreshed;
  const expired = page.loadMore(); requests[3].success({ statusCode: 409, data: { error: { code: 'snapshot_expired' } } }); await expired;
  assert.equal(page.data.state, 'error'); assert.deepEqual(page.data.items, []);
});

test('a withdrawn community clears visible topics during pagination', async () => {
  const { page, requests, navigations } = mount();
  const loaded = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)], { nextCursor: 'next' }) }); await loaded;
  const more = page.loadMore(); requests[1].success({ statusCode: 404, data: { error: { message: '已撤下' } } }); await more;
  assert.equal(page.data.state, 'error'); assert.deepEqual(page.data.pinned, []); assert.deepEqual(page.data.items, []);
  page.openTopic({ currentTarget: { dataset: { id: 102 } } }); assert.deepEqual(navigations, []);
});

test('pagination replaces pinned topics when the server no longer exposes them', async () => {
  const { page, requests } = mount();
  const loaded = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)], { nextCursor: 'next' }) }); await loaded;
  assert.deepEqual(page.data.pinned.map(x => x.id), [101]);
  const more = page.loadMore();
  requests[1].success({ statusCode: 200, data: response([topic(103)], { pinned: [] }) }); await more;
  assert.deepEqual(page.data.pinned, []); assert.deepEqual(page.data.items.map(x => x.id), [102, 103]);
});

test('a page without visible items but with a cursor is not reported as an empty community', async () => {
  const { page, requests } = mount();
  const loaded = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([], { pinned: [], nextCursor: 'next' }) }); await loaded;
  assert.equal(page.data.state, 'ok'); assert.equal(page.data.nextCursor, 'next');
});

test('late pagination after leaving cannot overwrite the refreshed community', async () => {
  const { page, requests } = mount();
  const loaded = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)], { nextCursor: 'next' }) }); await loaded;
  const more = page.loadMore(); page.onHide(); const refreshed = page.onShow();
  requests[2].success({ statusCode: 200, data: response([topic(104)]) }); await refreshed;
  requests[1].success({ statusCode: 200, data: response([topic(103)]) }); await more;
  assert.deepEqual(page.data.items.map(x => x.id), [104]);
});

test('changing server after loading prevents old discussion and compose actions', async () => {
  const { page, requests, navigations, app } = mount();
  const loaded = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)]) }); await loaded;
  app.globalData.apiBase = 'http://other';
  page.openTopic({ currentTarget: { dataset: { id: 102 } } }); page.compose();
  assert.equal(page.data.state, 'error'); assert.deepEqual(page.data.items, []); assert.deepEqual(navigations, []);
});

test('rapid sort changes keep only the latest response', async () => {
  const { page, requests } = mount();
  const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  const newer = page.setSort({ currentTarget: { dataset: { sort: 'new' } } });
  assert.match(requests[1].url, /\?sort=new$/);
  const activity = page.setSort({ currentTarget: { dataset: { sort: 'activity' } } });
  requests[2].success({ statusCode: 200, data: response([topic(104)]) }); await activity;
  requests[1].success({ statusCode: 200, data: response([topic(103)], { sort: 'new' }) }); await newer;
  requests[0].success({ statusCode: 200, data: response([topic(102)]) }); await first;
  assert.equal(page.data.sort, 'activity'); assert.deepEqual(page.data.items.map(item => item.id), [104]);
});

test('latest sort keeps its own pagination cursor and rejects a mismatched result', async () => {
  const { page, requests } = mount(); const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)]) }); await first;
  const newer = page.setSort({ currentTarget: { dataset: { sort: 'new' } } });
  requests[1].success({ statusCode: 200, data: response([topic(103)], { sort: 'new', nextCursor: 'new-cursor' }) }); await newer;
  const more = page.loadMore(); const duplicate = page.onReachBottom();
  assert.equal(requests.length, 3); assert.match(requests[2].url, /sort=new&cursor=new-cursor/);
  requests[2].success({ statusCode: 200, data: response([topic(104)], { sort: 'activity' }) }); await Promise.all([more, duplicate]);
  assert.deepEqual(page.data.items.map(item => item.id), [103]); assert.match(page.data.moreError, /失败/);
});

test('changing sort while an older page is loading discards that old page', async () => {
  const { page, requests } = mount(); const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)], { nextCursor: 'old-cursor' }) }); await first;
  const olderPage = page.loadMore();
  const newer = page.setSort({ currentTarget: { dataset: { sort: 'new' } } });
  requests[2].success({ statusCode: 200, data: response([topic(104)], { sort: 'new' }) }); await newer;
  requests[1].success({ statusCode: 200, data: response([topic(103)]) }); await olderPage;
  assert.equal(page.data.sort, 'new'); assert.deepEqual(page.data.items.map(item => item.id), [104]);
});

test('offline fixtures retain the selected community and invalid links do not guess a default', async () => {
  const { page, requests, navigations, app } = mount(); app.globalData.useFixture = true;
  await page.onLoad({ slug: 'homotopy' }); page.onShow();
  assert.equal(page.data.name, '同调与同伦'); assert.equal(page.data.state, 'ok');
  assert.ok(page.data.items.every(item => item.communitySlug === 'homotopy')); assert.equal(requests.length, 0);
  page.onHide(); page.compose(); assert.deepEqual(navigations, []);
  const invalid = mount(); await invalid.page.onLoad({ slug: '../bad' });
  assert.equal(invalid.page.data.state, 'error'); assert.equal(invalid.requests.length, 0);
});

test('offline fixture sort uses publication time or activity time with stable ties', async () => {
  const { page, app } = mount(); app.globalData.useFixture = true;
  await page.onLoad({ slug: 'number-theory' }); page.onShow();
  assert.deepEqual(page.data.items.slice(0, 3).map(item => item.id), [101, 102, 103]);
  await page.setSort({ currentTarget: { dataset: { sort: 'new' } } });
  assert.deepEqual(page.data.items.slice(0, 3).map(item => item.id), [102, 103, 104]);
});

test('return restores the first visible discussion by id after reordered pages and pinned changes', async () => {
  const { page, requests, navigations } = mount(); const scrolls = [];
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  global.wx.createSelectorQuery = () => ({ in() { return this; }, selectAll() { return this; },
    boundingClientRect() { return this; }, exec(done) { done([[
      { bottom: 0, dataset: { id: 101 } }, { bottom: 30, dataset: { id: 102 } },
      { bottom: 60, dataset: { id: 103 } }
    ]]); } });
  const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)], { nextCursor: 'old' }) }); await first;
  const more = page.loadMore(); requests[1].success({ statusCode: 200, data: response([topic(103), topic(104)]) }); await more;
  page.openTopic({ currentTarget: { dataset: { id: 103 } } });
  assert.deepEqual(navigations, ['/pages/discussion/detail?topicId=103&postNumber=1']);
  page.onHide(); const returned = page.onShow();
  requests[2].success({ statusCode: 200, data: response([topic(104)], { nextCursor: 'new' }) });
  await new Promise(setImmediate);
  assert.match(requests[3].url, /cursor=new/);
  requests[3].success({ statusCode: 200, data: response([topic(102), topic(103)], { pinned: [] }) }); await returned;
  assert.deepEqual(page.data.pinned, []);
  assert.deepEqual(page.data.items.map(item => item.id), [104, 102, 103]);
  assert.deepEqual(scrolls, ['#community-topic-102']);
});

test('return after the visible discussion is withdrawn does not scroll to a different topic', async () => {
  const { page, requests } = mount(); const scrolls = [];
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)]) }); await first;
  page.openTopic({ currentTarget: { dataset: { id: 102 } } }); page.onHide();
  const returned = page.onShow(); requests[1].success({ statusCode: 200, data: response([topic(103)]) }); await returned;
  assert.deepEqual(page.data.items.map(item => item.id), [103]);
  assert.match(page.data.moreError, /位置.*变化/);
  assert.deepEqual(scrolls, []);
});

test('failed page recheck keeps fresh results and does not claim the old position', async () => {
  const { page, requests } = mount(); const scrolls = [];
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)], { nextCursor: 'old' }) }); await first;
  const more = page.loadMore(); requests[1].success({ statusCode: 200, data: response([topic(103)]) }); await more;
  page.openTopic({ currentTarget: { dataset: { id: 103 } } }); page.onHide();
  const returned = page.onShow();
  requests[2].success({ statusCode: 200, data: response([topic(102)], { nextCursor: 'new' }) }); await new Promise(setImmediate);
  requests[3].success({ statusCode: 500, data: { error: { message: '重读失败' } } }); await returned;
  assert.deepEqual(page.data.items.map(item => item.id), [102]);
  assert.equal(page.data.nextCursor, 'new'); assert.match(page.data.moreError, /无法恢复/);
  assert.deepEqual(scrolls, []);
});

test('late viewport measurement cannot navigate after changing sort', async () => {
  const { page, requests, navigations } = mount(); let measure;
  global.wx.createSelectorQuery = () => ({ in() { return this; }, selectAll() { return this; },
    boundingClientRect() { return this; }, exec(done) { measure = done; } });
  const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)]) }); await first;
  page.openTopic({ currentTarget: { dataset: { id: 102 } } });
  const newer = page.setSort({ currentTarget: { dataset: { sort: 'new' } } });
  measure([[{ bottom: 20, dataset: { id: 102 } }]]);
  requests[1].success({ statusCode: 200, data: response([topic(103)], { sort: 'new' }) }); await newer;
  assert.deepEqual(navigations, []);
});

test('a discussion can move into pinned and retain its position', async () => {
  const { page, requests } = mount(); const scrolls = [];
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)]) }); await first;
  page.openTopic({ currentTarget: { dataset: { id: 102 } } }); page.onHide();
  const returned = page.onShow();
  requests[1].success({ statusCode: 200, data: response([topic(103)], { pinned: [topic(102)] }) }); await returned;
  assert.deepEqual(page.data.pinned.map(item => item.id), [102]);
  assert.deepEqual(scrolls, ['#community-topic-102']);
});

test('an expired snapshot during restoration clears the old discussion list', async () => {
  const { page, requests } = mount(); const scrolls = [];
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)], { nextCursor: 'old' }) }); await first;
  const more = page.loadMore(); requests[1].success({ statusCode: 200, data: response([topic(103)]) }); await more;
  page.openTopic({ currentTarget: { dataset: { id: 103 } } }); page.onHide(); const returned = page.onShow();
  requests[2].success({ statusCode: 200, data: response([topic(102)], { nextCursor: 'new' }) }); await new Promise(setImmediate);
  requests[3].success({ statusCode: 409, data: { error: { code: 'snapshot_expired' } } }); await returned;
  assert.equal(page.data.state, 'error'); assert.deepEqual(page.data.pinned, []); assert.deepEqual(page.data.items, []);
  assert.deepEqual(scrolls, []);
});

test('a position from a different server is not restored', async () => {
  const { page, requests, app } = mount(); const scrolls = [];
  global.wx.pageScrollTo = options => scrolls.push(options.selector);
  const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)]) }); await first;
  page.openTopic({ currentTarget: { dataset: { id: 102 } } }); page.onHide();
  app.globalData.apiBase = 'http://other'; const returned = page.onShow();
  requests[1].success({ statusCode: 200, data: response([topic(102)]) }); await returned;
  assert.equal(page.data.state, 'ok'); assert.doesNotMatch(page.data.moreError, /位置/);
  assert.deepEqual(scrolls, []);
});

test('a stalled viewport measurement falls back to the clicked discussion once', async () => {
  const { page, requests, navigations } = mount(); let measure;
  global.wx.createSelectorQuery = () => ({ in() { return this; }, selectAll() { return this; },
    boundingClientRect() { return this; }, exec(done) { measure = done; } });
  const first = page.onLoad({ slug: 'number-theory' }); page.onShow();
  requests[0].success({ statusCode: 200, data: response([topic(102)]) }); await first;
  page.openTopic({ currentTarget: { dataset: { id: 102 } } });
  await new Promise(resolve => setTimeout(resolve, 300));
  measure([[{ bottom: 20, dataset: { id: 101 } }]]);
  assert.deepEqual(navigations, ['/pages/discussion/detail?topicId=102&postNumber=1']);
});
