const test = require('node:test');
const assert = require('node:assert/strict');

function mount(respond, initialDraft) {
  let definition;
  let stored = { token: 'token-a', server: 'http://local', generation: 1,
    user: { forumUserId: 'user-a', handle: 'lin-an', emailVerified: true },
    drafts: initialDraft ? { correction: initialDraft } : {} };
  const requests = [];
  let storageFails = false;
  let readFails = false;
  let rawOverride;
  global.Page = (value) => { definition = value; };
  global.getApp = () => ({ globalData: { apiBase: 'http://local' } });
  global.wx = {
    getStorageSync(key) { if (readFails) throw new Error('storage read failed'); return key === 'community.session' ? (rawOverride === undefined ? JSON.stringify(stored) : rawOverride) : ''; },
    setStorageSync(key, value) { if (storageFails) throw new Error('disk full'); if (key === 'community.session') stored = JSON.parse(value); },
    request(options) {
      requests.push(options);
      Promise.resolve().then(() => respond(options)).then((value) => {
        if (value.network) options.fail(new Error('offline'));
        else options.success({ statusCode: value.status, data: value.body });
      });
    },
    navigateTo() {}
  };
  const path = require.resolve('../pages/correction/index');
  delete require.cache[path];
  require(path);
  const page = Object.assign({}, definition, { data: { ...definition.data },
    setData(value, done) { Object.assign(this.data, value); if (done) done(); } });
  return { page, requests, get stored() { return stored; }, set stored(value) { stored = value; },
    failStorage(value) { storageFails = value; }, failReads(value) { readFails = value; }, corruptSession(value) { rawOverride = value; } };
}

const post = { postNumber: 3, version: 1, sourceMarkdown: '原文', author: { handle: 'lin-an' } };
const event = (field, value) => ({ currentTarget: { dataset: { field } }, detail: { value } });

test('history entry loads private correction records without overwriting an existing draft', async () => {
  const draft = { topicId: 101, postNumber: 1, expectedVersion: 1, sourceMarkdown: '原有草稿', reason: '原因',
    intentId: 'correction-history-draft', submissionPending: false };
  const m = mount(() => ({ status: 200, body: { items: [{ correctionId: 7, topicId: 102,
    postNumber: 3, state: 'returned', reason: '理由', reviewReason: '补充条件', sourceMarkdown: '正文' }] } }), draft);
  await m.page.onLoad({ history: '1' });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(m.page.data.historyState, 'ready');
  assert.equal(m.page.data.history[0].reviewReason, '补充条件');
  assert.equal(m.page.data.sourceMarkdown, '原有草稿');
  assert.equal(m.stored.drafts.correction.sourceMarkdown, '原有草稿');
});

test('history entry without a draft opens records without a misleading draft warning', async () => {
  const m = mount(() => ({ status: 200, body: { items: [] } }));
  await m.page.onLoad({ history: '1' });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(m.page.data.historyState, 'ready');
  assert.equal(m.page.data.message, '');
});

test('author edits current floor and sends a versioned correction once', async () => {
  const m = mount((r) => {
    if (r.url.includes('/api/v1/discussions/102?')) return { status: 200, body: { targetState: 'visible', posts: [post] } };
    if (r.url.endsWith('/api/v1/capabilities')) return { status: 200, body: { postCorrection: true } };
    return { status: 200, body: { correctionId: 4, topicId: 102, postNumber: 3, state: 'pending', version: 1 } };
  });
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  assert.equal(m.page.data.sourceMarkdown, '原文');
  m.page.edit(event('sourceMarkdown', '更正正文'));
  m.page.edit(event('reason', '补充假设'));
  assert.equal(m.page.data.hasDraft, true);
  await m.page.submit();
  assert.equal(m.requests.filter(r => r.method === 'POST').length, 1);
  assert.deepEqual(m.requests.find(r => r.method === 'POST').data,
    { sourceMarkdown: '更正正文', reason: '补充假设', expectedVersion: 1, intentId: m.page.intentId });
  assert.match(m.page.data.message, /待审/);
  assert.deepEqual(m.stored.drafts.correction, {});
  assert.equal(m.page.data.hasDraft, false);
  await m.page.submit();
  assert.equal(m.requests.filter(r => r.method === 'POST').length, 1);
});

test('lost response is recovered by exact intent without a second post', async () => {
  let originalIntent;
  const m = mount((r) => {
    if (r.url.includes('/api/v1/discussions/102?')) return { status: 200, body: { targetState: 'visible', posts: [post] } };
    if (r.url.endsWith('/api/v1/capabilities')) return { status: 200, body: { postCorrection: true } };
    if (r.method === 'POST') { originalIntent = r.data.intentId; return { network: true }; }
    if (r.url.includes('/me/submissions/correction/')) return { status: 200, body: { found: true, kind: 'correction',
      correctionId: 5, topicId: 102, postNumber: 3, state: 'published', version: 2 } };
    throw new Error(r.url);
  });
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  m.page.edit(event('sourceMarkdown', '更正正文'));
  m.page.edit(event('reason', '更正理由'));
  await m.page.submit();
  assert.equal(m.stored.drafts.correction.submissionPending, true);
  await m.page.submit();
  assert.equal(m.requests.filter(r => r.method === 'POST').length, 1);
  assert.ok(m.requests.some(r => r.url.endsWith('/correction/' + originalIntent)));
  assert.match(m.page.data.message, /已公开/);
  assert.deepEqual(m.stored.drafts.correction, {});
});

test('old service and storage failure never send a correction', async () => {
  const m = mount((r) => r.url.includes('/api/v1/discussions/102?')
    ? { status: 200, body: { targetState: 'visible', posts: [post] } }
    : { status: 200, body: { topicKind: true } });
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  m.page.edit(event('sourceMarkdown', '新内容'));
  m.page.edit(event('reason', '原因'));
  await m.page.submit();
  assert.equal(m.requests.filter(r => r.method === 'POST').length, 0);
  assert.equal(m.stored.drafts.correction.sourceMarkdown, '新内容');
  m.failStorage(true);
  await m.page.submit();
  assert.equal(m.requests.filter(r => r.method === 'POST').length, 0);
});

test('mismatched receipt keeps the pending draft and never resends', async () => {
  const draft = { topicId: 102, postNumber: 3, expectedVersion: 1, sourceMarkdown: '草稿', reason: '原因',
    intentId: 'correction-old-1', submissionPending: true };
  const m = mount(() => ({ status: 200, body: { found: true, kind: 'correction', correctionId: 5,
    topicId: 102, postNumber: 4, state: 'published', version: 2 } }), draft);
  await m.page.onLoad({});
  await m.page.submit();
  assert.equal(m.stored.drafts.correction.submissionPending, true);
  assert.equal(m.requests.filter(r => r.method === 'POST').length, 0);
  assert.match(m.page.data.message, /回执|核对/);
});

test('another floor cannot overwrite an existing draft', async () => {
  const draft = { topicId: 101, postNumber: 1, expectedVersion: 1, sourceMarkdown: '原有草稿', reason: '原因',
    intentId: 'correction-old-2', submissionPending: false };
  const m = mount(() => { throw new Error('must not request'); }, draft);
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  m.page.edit(event('sourceMarkdown', '不应覆盖'));
  assert.equal(m.stored.drafts.correction.sourceMarkdown, '原有草稿');
  assert.match(m.page.data.message, /草稿/);
});

test('unable to persist pending intent prevents the request', async () => {
  const m = mount((r) => r.url.includes('/api/v1/discussions/102?')
    ? { status: 200, body: { targetState: 'visible', posts: [post] } }
    : { status: 200, body: { postCorrection: true } });
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  m.page.edit(event('sourceMarkdown', '保留正文'));
  m.page.edit(event('reason', '理由'));
  m.failStorage(true);
  await m.page.submit();
  assert.equal(m.requests.filter(r => r.method === 'POST').length, 0);
  assert.equal(m.stored.drafts.correction.sourceMarkdown, '保留正文');
  assert.match(m.page.data.message, /未发送/);
});

test('pending draft checks a missing receipt then retries identical request', async () => {
  const draft = { topicId: 102, postNumber: 3, expectedVersion: 1, sourceMarkdown: '待确认正文', reason: '理由',
    intentId: 'correction-pending-1', submissionPending: true };
  const m = mount((r) => r.method === 'GET'
    ? { status: 200, body: { found: false } }
    : { status: 200, body: { correctionId: 9, topicId: 102, postNumber: 3, state: 'pending', version: 1 } }, draft);
  await m.page.onLoad({});
  m.page.edit(event('sourceMarkdown', '不能修改'));
  await m.page.submit();
  assert.deepEqual(m.requests.map(r => r.method), ['GET', 'POST']);
  assert.deepEqual(m.requests[1].data, { sourceMarkdown: '待确认正文', reason: '理由', expectedVersion: 1, intentId: draft.intentId });
  assert.match(m.page.data.message, /待审/);
});

test('account switch during submission cannot clear or show the original draft', async () => {
  let resolvePost;
  const m = mount((r) => {
    if (r.url.includes('/api/v1/discussions/102?')) return { status: 200, body: { targetState: 'visible', posts: [post] } };
    if (r.url.endsWith('/api/v1/capabilities')) return { status: 200, body: { postCorrection: true } };
    return new Promise(resolve => { resolvePost = resolve; });
  });
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  m.page.edit(event('sourceMarkdown', '原用户内容'));
  m.page.edit(event('reason', '理由'));
  const pending = m.page.submit();
  while (!resolvePost) await new Promise(resolve => setTimeout(resolve, 0));
  const oldDraft = m.stored.drafts.correction;
  m.stored = { token: 'token-b', server: 'http://local', generation: 2,
    user: { forumUserId: 'user-b', handle: 'other', emailVerified: true }, drafts: {},
    suspendedDrafts: [{ owner: 'user-a', server: 'http://local', drafts: { correction: oldDraft } }] };
  m.page.onShow();
  resolvePost({ status: 200, body: { correctionId: 3, topicId: 102, postNumber: 3, state: 'published', version: 2 } });
  await pending;
  assert.equal(m.page.data.sourceMarkdown, '');
  assert.equal(m.page.data.ready, false);
  assert.equal(m.stored.suspendedDrafts[0].drafts.correction.sourceMarkdown, '原用户内容');
  assert.equal(m.stored.suspendedDrafts[0].drafts.correction.submissionPending, true);
});

test('editing a draft changed by another page cannot overwrite it', async () => {
  const m = mount(() => ({ status: 200, body: { targetState: 'visible', posts: [post] } }));
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  m.page.edit(event('sourceMarkdown', '第一个页面'));
  m.stored.drafts.correction.sourceMarkdown = '另一个页面的新内容';
  m.page.edit(event('reason', '不能覆盖'));
  assert.equal(m.stored.drafts.correction.sourceMarkdown, '另一个页面的新内容');
  assert.match(m.page.data.message, /其他页面/);
});

test('cannot edit someone else or a withdrawn floor', async () => {
  for (const response of [
    { targetState: 'visible', posts: [{ ...post, author: { handle: 'someone-else' } }] },
    { targetState: 'withdrawn', posts: [post] },
    { targetState: 'visible', posts: [{ ...post, version: undefined }] }
  ]) {
    const m = mount(() => ({ status: 200, body: response }));
    await m.page.onLoad({ topicId: '102', postNumber: '3' });
    assert.equal(m.page.data.ready, false);
    await m.page.submit();
    assert.equal(m.requests.filter(r => r.method === 'POST').length, 0);
  }
});

test('version conflict unlocks draft, whereas an intent conflict remains uncertain', async () => {
  for (const [code, pending] of [['version_conflict', false], ['intent_conflict', true]]) {
    const m = mount((r) => {
      if (r.url.includes('/api/v1/discussions/102?')) return { status: 200, body: { targetState: 'visible', posts: [post] } };
      if (r.url.endsWith('/api/v1/capabilities')) return { status: 200, body: { postCorrection: true } };
      return { status: 409, body: { error: { code, message: '原楼需要核对' } } };
    });
    await m.page.onLoad({ topicId: '102', postNumber: '3' });
    m.page.edit(event('sourceMarkdown', '保留的更正'));
    m.page.edit(event('reason', '理由'));
    await m.page.submit();
    assert.equal(m.stored.drafts.correction.submissionPending, pending);
    assert.equal(m.stored.drafts.correction.sourceMarkdown, '保留的更正');
  }
});

test('a late preview is discarded after editing or hiding', async () => {
  let resolvePreview;
  const m = mount((r) => r.url.includes('/content/preview')
    ? new Promise(resolve => { resolvePreview = resolve; })
    : { status: 200, body: { targetState: 'visible', posts: [post] } });
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  const pending = m.page.preview();
  while (!resolvePreview) await new Promise(resolve => setTimeout(resolve, 0));
  m.page.edit(event('sourceMarkdown', '新正文'));
  resolvePreview({ status: 200, body: { blocks: [{ type: 'formula', text: 'x^2' }] } });
  await pending;
  assert.equal(m.page.data.preview, null);
  assert.equal(m.page.data.previewLoading, false);
});

test('discard confirmation cannot erase a draft modified by another page', async () => {
  const draft = { topicId: 102, postNumber: 3, expectedVersion: 1, sourceMarkdown: '旧草稿', reason: '理由',
    intentId: 'correction-discard-1', submissionPending: true };
  const m = mount(() => { throw new Error('must not request'); }, draft);
  let dialog;
  global.wx.showModal = (options) => { dialog = options; };
  await m.page.onLoad({});
  m.page.discardDraft();
  assert.match(dialog.content, /可能已经生效/);
  m.stored.drafts.correction.sourceMarkdown = '其他页面内容';
  dialog.success({ confirm: true });
  assert.equal(m.stored.drafts.correction.sourceMarkdown, '其他页面内容');
  assert.match(m.page.data.message, /无法清除/);
});

test('hidden pending request can be recovered when page returns', async () => {
  let finish;
  const m = mount((r) => {
    if (r.url.includes('/api/v1/discussions/102?')) return { status: 200, body: { targetState: 'visible', posts: [post] } };
    if (r.url.endsWith('/api/v1/capabilities')) return { status: 200, body: { postCorrection: true } };
    if (r.method === 'POST') return new Promise(resolve => { finish = resolve; });
    return { status: 200, body: { found: true, kind: 'correction', correctionId: 5,
      topicId: 102, postNumber: 3, state: 'published', version: 2 } };
  });
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  m.page.edit(event('sourceMarkdown', '新正文'));
  m.page.edit(event('reason', '理由'));
  const first = m.page.submit();
  while (!finish) await new Promise(resolve => setTimeout(resolve, 0));
  m.page.onHide();
  finish({ status: 200, body: { correctionId: 5, topicId: 102, postNumber: 3, state: 'published', version: 2 } });
  await first;
  m.page.onShow();
  assert.equal(m.page.data.busy, false);
  assert.equal(m.page.data.submissionPending, true);
  await m.page.submit();
  assert.equal(m.requests.filter(r => r.method === 'POST').length, 1);
  assert.equal(m.page.data.done, true);
});

test('malformed numeric receipt does not clear a pending draft', async () => {
  const draft = { topicId: 102, postNumber: 3, expectedVersion: 1, sourceMarkdown: '草稿', reason: '原因',
    intentId: 'correction-number-1', submissionPending: true };
  const m = mount(() => ({ status: 200, body: { found: true, kind: 'correction', correctionId: '5',
    topicId: 102, postNumber: 3, state: 'published', version: 2 } }), draft);
  await m.page.onLoad({});
  await m.page.submit();
  assert.equal(m.stored.drafts.correction.submissionPending, true);
  assert.match(m.page.data.message, /回执/);
});

test('history is private and a late response is not shown after account switch', async () => {
  let finish;
  const m = mount(() => new Promise(resolve => { finish = resolve; }));
  await m.page.onLoad({});
  const loading = m.page.refreshHistory();
  while (!finish) await new Promise(resolve => setTimeout(resolve, 0));
  m.stored = { token: 'b', server: 'http://local', generation: 2,
    user: { forumUserId: 'user-b', handle: 'other', emailVerified: true }, drafts: {} };
  m.page.onShow();
  finish({ status: 200, body: { items: [{ correctionId: 1, topicId: 102, postNumber: 3,
    state: 'returned', sourceMarkdown: '原账号私有更正' }] } });
  await loading;
  assert.deepEqual(m.page.data.history, []);
  assert.equal(m.page.data.historyState, 'idle');
});

test('invalid stored correction drafts are preserved instead of overwritten', async () => {
  for (const invalid of [null, false, 0, 'broken', []]) {
    const m = mount(() => { throw new Error('must not fetch'); });
    m.stored.drafts.correction = invalid;
    await m.page.onLoad({ topicId: '102', postNumber: '3' });
    m.page.edit(event('sourceMarkdown', '不能覆盖'));
    assert.deepEqual(m.stored.drafts.correction, invalid);
    assert.match(m.page.data.message, /草稿无法核对/);
  }
});

test('history displays review state without exposing another account', async () => {
  const m = mount(() => ({ status: 200, body: { items: [
    { correctionId: 5, topicId: 102, postNumber: 3, state: 'returned', reason: '补充', reviewReason: '请补假设', sourceMarkdown: '退回的正文' },
    { correctionId: 6, topicId: 102, postNumber: 4, state: 'unexpected' },
    { correctionId: '7', topicId: 102, postNumber: 4, state: 'published' }
  ] } }));
  await m.page.onLoad({});
  await m.page.refreshHistory();
  assert.equal(m.page.data.historyState, 'ready');
  assert.equal(m.page.data.history.length, 2);
  assert.equal(m.page.data.history[0].label, '已退回');
  assert.equal(m.page.data.history[0].reviewReason, '请补假设');
  assert.equal(m.page.data.history[0].sourceMarkdown, '退回的正文');
  assert.equal(m.page.data.history[1].label, '状态待核对');
});

test('a failed original-floor read can be retried without changing a draft', async () => {
  let count = 0;
  const m = mount(() => ++count === 1 ? { network: true }
    : { status: 200, body: { targetState: 'visible', posts: [post] } });
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  assert.equal(m.page.data.ready, false);
  m.page.retryFloor();
  for (let i = 0; i < 50 && !m.page.data.ready; i++) await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(m.page.data.ready, true);
  assert.equal(m.page.data.sourceMarkdown, '原文');
  assert.deepEqual(m.stored.drafts, {});
});

test('a storage read failure preserves unsaved text and does not send', async () => {
  const m = mount(() => ({ status: 200, body: { targetState: 'visible', posts: [post] } }));
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  m.failStorage(true);
  m.page.edit(event('sourceMarkdown', '尚未写入磁盘的正文'));
  m.failReads(true);
  m.page.edit(event('reason', '不会清空正文'));
  await m.page.submit();
  assert.equal(m.page.data.sourceMarkdown, '尚未写入磁盘的正文');
  assert.match(m.page.data.message, /页面内容已保留/);
  assert.equal(m.requests.filter(r => r.method === 'POST').length, 0);
});

test('storage failure after a response does not lose a pending record or leave the page busy', async () => {
  let finish;
  const m = mount((r) => {
    if (r.url.includes('/api/v1/discussions/102?')) return { status: 200, body: { targetState: 'visible', posts: [post] } };
    if (r.url.endsWith('/api/v1/capabilities')) return { status: 200, body: { postCorrection: true } };
    return new Promise(resolve => { finish = resolve; });
  });
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  m.page.edit(event('sourceMarkdown', '保留的待确认正文'));
  m.page.edit(event('reason', '理由'));
  const pending = m.page.submit();
  while (!finish) await new Promise(resolve => setTimeout(resolve, 0));
  m.failReads(true);
  finish({ status: 200, body: { correctionId: 3, topicId: 102, postNumber: 3, state: 'published', version: 2 } });
  await pending;
  assert.equal(m.page.data.busy, false);
  assert.equal(m.page.data.sourceMarkdown, '保留的待确认正文');
  assert.equal(m.stored.drafts.correction.submissionPending, true);
  assert.match(m.page.data.message, /页面内容已保留/);
});

test('corrupt session data does not erase unsaved correction text', async () => {
  const m = mount(() => ({ status: 200, body: { targetState: 'visible', posts: [post] } }));
  await m.page.onLoad({ topicId: '102', postNumber: '3' });
  m.failStorage(true);
  m.page.edit(event('sourceMarkdown', '只能在页面中的正文'));
  m.corruptSession('{bad json');
  m.page.onShow();
  await m.page.submit();
  assert.equal(m.page.data.sourceMarkdown, '只能在页面中的正文');
  assert.match(m.page.data.message, /页面内容已保留/);
  assert.equal(m.requests.filter(r => r.method === 'POST').length, 0);
});
