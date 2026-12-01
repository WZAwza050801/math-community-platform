const test = require('node:test');
const assert = require('node:assert/strict');
const demo = require('../fixtures/demo.json');
const { discussionView } = require('../utils/read_model');

test('floor correction count is taken only from valid public data', () => {
  const view = discussionView({posts: [
    {postNumber: 1, correctionCount: 2}, {postNumber: 2, correctionCount: -1},
    {postNumber: 3, correctionCount: '2'}, {postNumber: 4}
  ]});
  assert.deepEqual(view.posts.map(post => post.correctionCount), [2, 0, 0, 0]);
});

test('only the current author can open the correction for a visible versioned floor', async () => {
  const discussion = { ...demo.discussion102, targetPostNumber: 3, targetState: 'visible',
    posts: [{ postNumber: 3, version: 2, sourceMarkdown: '原文', author: { handle: 'lin-an', nickname: '林安' } }] };
  const { page, navigation } = mount('../pages/discussion/detail', discussion);
  let stored = { token: 'a', server: 'http://local', generation: 1,
    user: { forumUserId: 'user-a', handle: 'lin-an' }, drafts: {} };
  global.wx.getStorageSync = () => JSON.stringify(stored);
  await page.onLoad({ topicId: '102', postNumber: '3' });
  assert.equal(page.data.posts[0].canCorrect, true);
  page.correctFloor({ currentTarget: { dataset: { number: 3 } } });
  assert.deepEqual(navigation, ['/pages/correction/index?topicId=102&postNumber=3']);
  stored = { ...stored, token: 'b', generation: 2, user: { forumUserId: 'user-b', handle: 'other' } };
  page.correctFloor({ currentTarget: { dataset: { number: 3 } } });
  assert.equal(navigation.length, 1);
});

function mount(modulePath, response) {
  let definition;
  const navigation = [];
  global.Page = (value) => { definition = value; };
  global.getApp = () => ({ globalData: { useFixture: false, apiBase: 'http://local' } });
  global.getCurrentPages = () => [{}, {}];
  global.wx = {
    getStorageSync: () => '',
    request(options) { options.success({ statusCode: 200, data: response }); },
    navigateTo(options) { navigation.push(options.url); },
    pageScrollTo() {}
  };
  const path = require.resolve(modulePath);
  delete require.cache[path];
  require(path);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    setData(value, done) { Object.assign(this.data, value); if (done) done(); }
  });
  return { page, navigation };
}

test('discussion opens its associated problem while preserving the visited floor', async () => {
  const discussion = { ...demo.discussion102, targetPostNumber: 4, targetState: 'visible',
    problemUids: ['Q-A', 'Q-B'] };
  const { page, navigation } = mount('../pages/discussion/detail', discussion);
  await page.onLoad({ topicId: '102', postNumber: '4' });
  assert.deepEqual(page.data.problemUids, ['Q-A', 'Q-B']);
  page.openProblem({ currentTarget: { dataset: { uid: 'Q-A' } } });
  assert.deepEqual(navigation, ['/pages/problems/detail?uid=Q-A&topicId=102&postNumber=4']);
  page.openProblem({ currentTarget: { dataset: { uid: 'Q-NOT-RELATED' } } });
  assert.equal(navigation.length, 1);
});

test('copy source uses the current visible floor and stops after the page hides', async () => {
  const { page } = mount('../pages/discussion/detail', demo.discussion102);
  const copied = [];
  global.wx.setClipboardData = ({ data }) => copied.push(data);
  await page.onLoad({ topicId: '102', postNumber: '3' });
  const target = page.data.posts.find((post) => post.postNumber === 3);
  page.copyFloorSource({ currentTarget: { dataset: { number: 3 } } });
  assert.deepEqual(copied, [target.sourceMarkdown]);
  page.copyFloorSource({ currentTarget: { dataset: { number: 999 } } });
  page.onHide();
  page.copyFloorSource({ currentTarget: { dataset: { number: 3 } } });
  assert.equal(copied.length, 1);
});

test('open source from body keeps the originating floor and refuses stale actions', async () => {
  const { page, navigation } = mount('../pages/discussion/detail', demo.discussion102);
  await page.onLoad({ topicId: '102', postNumber: '3' });
  const post = page.data.posts.find((item) => item.postNumber === 3);
  const blockIndex = post.contentBlocks.findIndex((block) => (block.links || []).some((link) => link.href === '/sources/source-01'));
  assert.ok(blockIndex >= 0);
  const linkIndex = post.contentBlocks[blockIndex].links.findIndex((link) => link.href === '/sources/source-01');
  const event = { currentTarget: { dataset: { number: 3, block: blockIndex, link: linkIndex } } };
  page.openContentLink(event);
  assert.deepEqual(navigation, ['/pages/source/index?id=source-01&topicId=102&postNumber=3']);
  page.onHide();
  page.openContentLink(event);
  assert.equal(navigation.length, 1);
});

test('body links use checked paths, copy external links, and ignore stale failures', async () => {
  const post = { postNumber: 3, postId: 3, sourceMarkdown: '链接', author: { nickname: '测试' }, blocks: [
    { type: 'paragraph', inlines: [
      { type: 'link', text: '问题', href: '/problems/Q-A' },
      { type: 'link', text: '楼层', href: '/discussions/102?postNumber=4#post-4' },
      { type: 'link', text: '新闻', href: '/news/news-demo-01' },
      { type: 'link', text: '论文', href: 'https://example.org/paper' },
      { type: 'link', text: '无效', href: 'javascript:alert(1)' }
    ] }
  ] };
  const { page } = mount('../pages/discussion/detail', { topic: { title: '测试' }, posts: [post], targetState: 'visible' });
  const opened = [];
  const copied = [];
  global.wx.navigateTo = (options) => opened.push(options);
  global.wx.setClipboardData = ({ data }) => copied.push(data);
  await page.onLoad({ topicId: '102', postNumber: '3' });
  for (let link = 0; link < 4; link++) page.openContentLink({ currentTarget: { dataset: { number: 3, block: 0, link } } });
  assert.deepEqual(opened.map((item) => item.url), [
    '/pages/problems/detail?uid=Q-A&topicId=102&postNumber=3',
    '/pages/discussion/detail?topicId=102&postNumber=4',
    '/pages/news/detail?slug=news-demo-01'
  ]);
  assert.deepEqual(copied, ['https://example.org/paper']);
  global.wx.setClipboardData = ({ fail }) => fail();
  page.openContentLink({ currentTarget: { dataset: { number: 3, block: 0, link: 3 } } });
  assert.equal(page.data.notice, '复制链接失败，请重试。');
  page.openContentLink({ currentTarget: { dataset: { number: 3, block: 0, link: 4 } } });
  assert.equal(opened.length, 3);
  page.onHide();
  opened[0].fail();
  assert.notEqual(page.data.notice, '链接暂时无法打开，请返回后重试。');
});

test('problem and its evidence keep the visited floor rather than the first linked floor', async () => {
  const { page, navigation } = mount('../pages/problems/detail', demo.problemQA);
  await page.onLoad({ uid: 'Q-A', topicId: '102', postNumber: '4' });
  assert.equal(page.data.floorTopic, 102);
  assert.equal(page.data.floorPost, 4);
  assert.equal(page.data.returningToOrigin, true);
  page.openSource();
  page.openEventSource({ currentTarget: { dataset: { id: 'E2' } } });
  page.openFloor();
  assert.deepEqual(navigation, [
    '/pages/source/index?id=source-01&topicId=102&postNumber=4',
    '/pages/source/index?id=source-02&topicId=102&postNumber=4',
    '/pages/discussion/detail?topicId=102&postNumber=4'
  ]);
});

test('problem offers every associated floor while preserving the return floor', async () => {
  const problem = { ...demo.problemQA, discussions: [
    { topicId: 101, postNumber: 1 }, { topicId: 102, postNumber: 3 }
  ] };
  const { page, navigation } = mount('../pages/problems/detail', problem);
  await page.onLoad({ uid: 'Q-A', topicId: '102', postNumber: '4' });
  assert.equal(page.data.returningToOrigin, true);
  assert.deepEqual(page.data.otherDiscussions.map((item) => [item.topicId, item.postNumber]), [[101, 1], [102, 3]]);
  page.openRelatedFloor({ currentTarget: { dataset: { topic: 101, post: 1 } } });
  assert.deepEqual(navigation, ['/pages/discussion/detail?topicId=101&postNumber=1']);
  page.openRelatedFloor({ currentTarget: { dataset: { topic: 999, post: 1 } } });
  page.onHide();
  page.openRelatedFloor({ currentTarget: { dataset: { topic: 102, post: 3 } } });
  assert.equal(navigation.length, 1);
});

test('unrelated or invalid return context does not replace a published association', async () => {
  for (const query of [
    { uid: 'Q-A', topicId: '999', postNumber: '4' },
    { uid: 'Q-A', topicId: '102', postNumber: '-1' },
    { uid: 'Q-A', topicId: '102', postNumber: '9007199254740992' }
  ]) {
    const { page } = mount('../pages/problems/detail', demo.problemQA);
    await page.onLoad(query);
    assert.equal(page.data.floorTopic, 102);
    assert.equal(page.data.floorPost, 3);
    assert.equal(page.data.returningToOrigin, false);
  }
});

test('return to an existing discussion pops to the visited floor for revalidation', async () => {
  const { page, navigation } = mount('../pages/problems/detail', demo.problemQA);
  await page.onLoad({ uid: 'Q-A', topicId: '102', postNumber: '4' });
  const discussion = { route: 'pages/discussion/detail', topicId: 102, postNumber: 4 };
  global.getCurrentPages = () => [{}, discussion, {}, page];
  let delta;
  global.wx.navigateBack = (options) => { delta = options.delta; };
  page.openFloor();
  assert.equal(delta, 2);
  assert.deepEqual(navigation, []);
});

test('withdrawn target or unrelated problem cannot be opened from discussion', async () => {
  const discussion = { ...demo.discussion102, targetPostNumber: 4, targetState: 'withdrawn',
    problemUids: ['Q-A'] };
  const { page, navigation } = mount('../pages/discussion/detail', discussion);
  await page.onLoad({ topicId: '102', postNumber: '4' });
  page.openProblem({ currentTarget: { dataset: { uid: 'Q-A' } } });
  assert.deepEqual(navigation, []);
});

test('quote source is shown only while public and opens the original floor', async () => {
  const post = { postNumber: 12, postId: 12, sourceMarkdown: '回应', author: { nickname: '测试' },
    quoteRef: { state: 'visible', topicId: 101, postNumber: 2, excerpt: '公开摘录' } };
  const { page, navigation } = mount('../pages/discussion/detail', { topic: { id: 102, title: '测试' }, posts: [post], targetState: 'visible' });
  await page.onLoad({ topicId: '102', postNumber: '12' });
  assert.equal(page.data.posts[0].quoteRef.excerpt, '公开摘录');
  page.openQuote({ currentTarget: { dataset: { number: 12 } } });
  assert.deepEqual(navigation, ['/pages/discussion/detail?topicId=101&postNumber=2']);
  page.onHide();
  page.openQuote({ currentTarget: { dataset: { number: 12 } } });
  assert.equal(navigation.length, 1);
  const withdrawn = require('../utils/read_model').discussionView({ posts: [{ ...post,
    quoteRef: { state: 'withdrawn', topicId: 101, postNumber: 2, excerpt: '不得显示' } }] });
  assert.equal(withdrawn.posts[0].quoteRef.excerpt, undefined);
  assert.equal(withdrawn.posts[0].quoteRef.state, 'withdrawn');
  const invalid = require('../utils/read_model').discussionView({ posts: [{ ...post,
    quoteRef: { state: 'visible', topicId: 0, postNumber: 2, excerpt: '无效来源' } }] });
  assert.deepEqual(invalid.posts[0].quoteRef, { state: 'withdrawn' });
});

test('changed source hides the stale quote while retaining its original floor link', async () => {
  const post = { postNumber: 12, postId: 12, sourceMarkdown: '回应', author: { nickname: '测试' },
    quoteRef: { state: 'visible', sourceChanged: true, topicId: 101, postNumber: 2, excerpt: '不得显示的旧摘录' } };
  const { page, navigation } = mount('../pages/discussion/detail', { topic: { id: 102, title: '测试' }, posts: [post], targetState: 'visible' });
  await page.onLoad({ topicId: '102', postNumber: '12' });
  assert.equal(page.data.posts[0].quoteRef.sourceChanged, true);
  assert.equal(page.data.posts[0].quoteRef.excerpt, '');
  page.openQuote({ currentTarget: { dataset: { number: 12 } } });
  assert.deepEqual(navigation, ['/pages/discussion/detail?topicId=101&postNumber=2']);
});

test('unverified legacy quote hides excerpt and retains its original floor link', async () => {
  const post = { postNumber: 12, postId: 12, sourceMarkdown: '回应', author: { nickname: '测试' },
    quoteRef: { state: 'visible', sourceUnverified: true, topicId: 101, postNumber: 2, excerpt: '旧引用摘录' } };
  const { page, navigation } = mount('../pages/discussion/detail', { topic: { id: 102, title: '测试' }, posts: [post], targetState: 'visible' });
  await page.onLoad({ topicId: '102', postNumber: '12' });
  assert.equal(page.data.posts[0].quoteRef.sourceUnverified, true);
  assert.equal(page.data.posts[0].quoteRef.excerpt, '');
  page.openQuote({ currentTarget: { dataset: { number: 12 } } });
  assert.deepEqual(navigation, ['/pages/discussion/detail?topicId=101&postNumber=2']);
});
