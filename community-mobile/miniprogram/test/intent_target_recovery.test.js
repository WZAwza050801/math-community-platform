const assert = require('node:assert/strict');
const test = require('node:test');

function mount(mode, pending, receiptTopic) {
  let definition;
  let stored = {
    token: 'session-a', server: 'http://127.0.0.1:8000',
    user: { forumUserId: 'user-a', handle: 'lin-an', emailVerified: true }, generation: 1,
    drafts: { [mode]: { intentId: `target-${mode}-01`, sourceMarkdown: '需要保留的草稿',
      topicId: '102', postNumber: '3', excerpt: '原楼', expectedVersion: '2', submissionPending: pending } }
  };
  const requests = [];
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { useFixture: false, apiBase: 'http://127.0.0.1:8000' } });
  global.wx = {
    getStorageSync: (key) => key === 'community.session' ? JSON.stringify(stored) : '',
    setStorageSync(key, value) { if (key === 'community.session') stored = JSON.parse(value); },
    request(options) {
      requests.push(options);
      const body = { topicId: receiptTopic, postNumber: mode === 'question' ? 8 : 1,
        state: mode === 'question' ? 'published' : 'pending', version: 3 };
      if (options.method === 'GET') Object.assign(body, { found: true, kind: mode === 'question' ? 'reply' : 'revision' });
      options.success({ statusCode: 200, data: body });
    }
  };
  const modulePath = require.resolve('../pages/composer/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data },
    setData(next) { Object.assign(this.data, next); } });
  definition.onLoad.call(page, { mode, topicId: '102', postNumber: '3', expectedVersion: '2' });
  return { definition, page, requests, get stored() { return stored; } };
}

for (const mode of ['question', 'revise']) {
  for (const pending of [true, false]) {
    const kind = pending ? 'status lookup' : 'submission';
    test(`${mode}: mismatched ${kind} receipt preserves the pending draft`, async () => {
      const mounted = mount(mode, pending, 101);
      await mounted.definition.submit.call(mounted.page);
      assert.equal(mounted.requests.length, 1);
      assert.equal(mounted.requests[0].method, pending ? 'GET' : 'POST');
      assert.equal(mounted.page.data.ok, false);
      assert.equal(mounted.page.data.submissionPending, true);
      assert.equal(mounted.stored.drafts[mode].submissionPending, true);
      assert.equal(mounted.stored.drafts[mode].sourceMarkdown, '需要保留的草稿');
    });

    test(`${mode}: matching ${kind} receipt completes normally`, async () => {
      const mounted = mount(mode, pending, 102);
      await mounted.definition.submit.call(mounted.page);
      assert.equal(mounted.requests.length, 1);
      assert.equal(mounted.page.data.ok, true);
      assert.equal(mounted.page.data.submissionPending, false);
      assert.equal(mounted.stored.drafts[mode].submissionPending, undefined);
    });
  }
}
