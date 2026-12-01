const assert = require("node:assert/strict");
const test = require("node:test");

function mountComposer({ mode = "proof", draft, respond }) {
  let definition;
  let stored = {
    token: "session-a", server: "http://127.0.0.1:8000",
    user: { forumUserId: "user-a", handle: "lin-an", emailVerified: true },
    generation: 1,
    drafts: { [mode]: draft }
  };
  const requests = [];
  global.Page = (page) => { definition = page; };
  global.getApp = () => ({ globalData: { useFixture: false, apiBase: "http://127.0.0.1:8000" } });
  global.wx = {
    getStorageSync(key) {
      return key === "community.session" ? JSON.stringify(stored) : "";
    },
    setStorageSync(key, value) {
      if (key === "community.session") stored = JSON.parse(value);
    },
    request(options) {
      requests.push(options);
      const result = respond(options);
      if (result && typeof result.then === "function") {
        result.then((value) => options.success({ statusCode: value.status, data: value.body }));
      } else {
        options.success({ statusCode: result.status, data: result.body });
      }
    }
  };
  const modulePath = require.resolve("../pages/composer/index");
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    setData(next) { Object.assign(this.data, next); }
  });
  return { definition, page, requests, get stored() { return stored; }, set stored(value) { stored = value; } };
}

test("topic kind is saved with draft and sent only after server support is confirmed", async () => {
  const mounted = mountComposer({ draft: { title: "新问题", sourceMarkdown: "合成正文" },
    respond(options) {
      if (options.url.endsWith('/api/v1/capabilities')) return { status: 200, body: { topicKind: true } };
      return { status: 200, body: { topicId: 117, state: 'pending', topicKind: 'new_question' } };
    }
  });
  mounted.page.onLoad({ mode: 'proof' });
  mounted.page.chooseTopicKind({ detail: { value: '3' } });
  assert.equal(mounted.stored.drafts.proof.topicKind, 'new_question');
  await mounted.page.submit();
  assert.deepEqual(mounted.requests.map(r => r.method), ['GET', 'POST']);
  assert.equal(mounted.requests[1].data.topicKind, 'new_question');
  assert.equal(mounted.page.data.ok, true);
});

test("old server cannot silently discard chosen topic kind", async () => {
  const mounted = mountComposer({ draft: { title: '新问题', sourceMarkdown: '合成正文' },
    respond() { return { status: 404, body: {} }; }
  });
  mounted.page.onLoad({ mode: 'proof' });
  mounted.page.chooseTopicKind({ detail: { value: '3' } });
  await mounted.page.submit();
  assert.equal(mounted.requests.length, 1);
  assert.match(mounted.page.data.message, /类型|服务/);
  assert.equal(mounted.stored.drafts.proof.topicKind, 'new_question');
  assert.equal(mounted.page.data.submissionPending, false);
});

test("old pending topic is retried without adding a kind field", async () => {
  const mounted = mountComposer({ draft: { intentId: 'old-intent', title: '旧稿', sourceMarkdown: '正文', submissionPending: true },
    respond(options) {
      if (options.method === 'GET') return { status: 200, body: { found: false } };
      return { status: 200, body: { topicId: 117, state: 'pending' } };
    }
  });
  mounted.page.onLoad({ mode: 'proof' });
  await mounted.page.submit();
  assert.deepEqual(mounted.requests.map(r => r.method), ['GET', 'POST']);
  assert.equal(Object.hasOwn(mounted.requests[1].data, 'topicKind'), false);
  assert.equal(mounted.requests[1].data.intentId, 'old-intent');
});

test("pending typed topic checks receipt before server capability and retains uncertainty", async () => {
  let found = false;
  const mounted = mountComposer({ draft: { intentId: 'typed-pending', title: '旧稿', sourceMarkdown: '正文',
      topicKind: 'new_question', submissionPending: true },
    respond(options) {
      if (options.url.includes('/submissions/')) return { status: 200, body: found ? { found: true, topicId: 117, state: 'pending', topicKind: 'new_question' } : { found: false } };
      return { status: 404, body: {} };
    }
  });
  mounted.page.onLoad({ mode: 'proof' });
  await mounted.page.submit();
  assert.deepEqual(mounted.requests.map(r => r.method), ['GET', 'GET']);
  assert.equal(mounted.stored.drafts.proof.submissionPending, true);
  assert.equal(mounted.stored.drafts.proof.topicKind, 'new_question');
  found = true;
  await mounted.page.submit();
  assert.equal(mounted.requests.length, 3);
  assert.equal(mounted.page.data.ok, true);
});

test("missing type in a successful receipt never clears the pending draft", async () => {
  const mounted = mountComposer({ draft: { title: '新问题', sourceMarkdown: '正文', topicKind: 'new_question' },
    respond(options) {
      if (options.url.endsWith('/api/v1/capabilities')) return { status: 200, body: { topicKind: true } };
      return { status: 200, body: { topicId: 117, state: 'pending' } };
    }
  });
  mounted.page.onLoad({ mode: 'proof' });
  await mounted.page.submit();
  assert.equal(mounted.page.data.ok, false);
  assert.equal(mounted.stored.drafts.proof.submissionPending, true);
  assert.equal(mounted.stored.drafts.proof.topicKind, 'new_question');
  assert.match(mounted.page.data.message, /类型|核对/);
});

test("account change during capability lookup cannot post or overwrite the new account draft", async () => {
  let finish;
  const mounted = mountComposer({ draft: { title: 'A', sourceMarkdown: '正文', topicKind: 'new_question' },
    respond() { return new Promise(resolve => { finish = resolve; }); }
  });
  mounted.page.onLoad({ mode: 'proof' });
  const submitting = mounted.page.submit();
  mounted.stored = { token: 'session-b', server: 'http://127.0.0.1:8000',
    user: { forumUserId: 'user-b', emailVerified: true }, generation: 2, drafts: { proof: { title: 'B draft' } } };
  finish({ status: 200, body: { topicKind: true } });
  await submitting;
  assert.equal(mounted.requests.length, 1);
  assert.deepEqual(mounted.stored.drafts.proof, { title: 'B draft' });
  assert.equal(mounted.page.data.topicKind, '');
});

test("switching accounts during status lookup never replays or stores the old draft", async () => {
  let finishStatus;
  const mounted = mountComposer({
    draft: { intentId: "proof-account-a", title: "A private title", sourceMarkdown: "A private body", submissionPending: true },
    respond() { return new Promise((resolve) => { finishStatus = resolve; }); }
  });
  mounted.definition.onLoad.call(mounted.page, { mode: "proof" });
  const submitting = mounted.definition.submit.call(mounted.page);
  assert.equal(mounted.requests.length, 1);
  mounted.stored = { token: "session-b", server: "http://127.0.0.1:8000", user: { forumUserId: "user-b", emailVerified: true }, generation: 2, drafts: { proof: { title: "B draft" } } };
  finishStatus({ status: 200, body: { found: false } });
  await submitting;
  assert.equal(mounted.requests.length, 1);
  assert.deepEqual(mounted.stored.drafts.proof, { title: "B draft" });
  assert.equal(mounted.page.data.sourceMarkdown, "");
  assert.equal(mounted.page.data.title, "");
});

test("switching accounts while a submission is in flight preserves the new account draft", async () => {
  let finishPost;
  const mounted = mountComposer({
    draft: { intentId: "proof-in-flight", title: "A title", sourceMarkdown: "A body" },
    respond() { return new Promise((resolve) => { finishPost = resolve; }); }
  });
  mounted.definition.onLoad.call(mounted.page, { mode: "proof" });
  const submitting = mounted.definition.submit.call(mounted.page);
  assert.equal(mounted.requests[0].header.Authorization, "Bearer session-a");
  mounted.stored = { token: "session-b", server: "http://127.0.0.1:8000", user: { forumUserId: "user-b", emailVerified: true }, generation: 2, drafts: { proof: { title: "B draft" } } };
  mounted.definition.onShow.call(mounted.page);
  finishPost({ status: 200, body: { topicId: 117, state: "pending" } });
  await submitting;
  assert.deepEqual(mounted.stored.drafts.proof, { title: "B draft" });
  assert.equal(mounted.page.data.ok, false);
  assert.equal(mounted.page.data.sourceMarkdown, "");
});

test("pending proof recovers the server status without posting twice", async () => {
  const mounted = mountComposer({
    draft: {
      intentId: "proof-intent-01",
      title: "合成证明",
      sourceMarkdown: "正文",
      communityId: "number-theory",
      submissionPending: true
    },
    respond(options) {
      assert.equal(options.method, "GET");
      return {
        status: 200,
        body: { found: true, kind: "topic", topicId: 117, postNumber: 1, state: "pending", version: 1 }
      };
    }
  });
  mounted.definition.onLoad.call(mounted.page, { mode: "proof" });

  await mounted.definition.submit.call(mounted.page);

  assert.equal(mounted.requests.length, 1);
  assert.equal(mounted.requests[0].url, "http://127.0.0.1:8000/api/v1/me/submissions/topic/proof-intent-01");
  assert.equal(mounted.requests[0].header.Authorization, "Bearer session-a");
  assert.equal(mounted.page.data.ok, true);
  assert.match(mounted.page.data.message, /主题 117/);
  assert.equal(mounted.stored.drafts.proof.submissionPending, undefined);
});

test("pending question checks reply status, then replays the same intent if absent", async () => {
  const mounted = mountComposer({
    mode: "question",
    draft: {
      intentId: "question-intent-01",
      sourceMarkdown: "这一步是否需要紧性？",
      topicId: "102",
      postNumber: "3",
      excerpt: "仍需紧性假设",
      submissionPending: true
    },
    respond(options) {
      if (options.method === "GET") return { status: 200, body: { found: false } };
      return { status: 200, body: { topicId: 102, postNumber: 8, state: "published" } };
    }
  });
  mounted.definition.onLoad.call(mounted.page, { mode: "question", topicId: "102", postNumber: "3" });

  await mounted.definition.submit.call(mounted.page);

  assert.deepEqual(mounted.requests.map((request) => request.method), ["GET", "POST"]);
  assert.equal(mounted.requests[0].url, "http://127.0.0.1:8000/api/v1/me/submissions/reply/question-intent-01");
  assert.equal(mounted.requests[1].data.intentId, "question-intent-01");
  assert.equal(mounted.page.data.ok, true);
  assert.equal(mounted.page.data.submissionPending, false);
});

test("failed status lookup keeps the draft pending and does not submit", async () => {
  const mounted = mountComposer({
    draft: {
      intentId: "proof-intent-02",
      title: "合成证明",
      sourceMarkdown: "正文",
      submissionPending: true
    },
    respond() {
      return { status: 503, body: { error: { message: "服务暂不可用" } } };
    }
  });
  mounted.definition.onLoad.call(mounted.page, { mode: "proof" });

  await mounted.definition.submit.call(mounted.page);

  assert.equal(mounted.requests.length, 1);
  assert.equal(mounted.page.data.submitting, false);
  assert.equal(mounted.page.data.submissionPending, true);
  assert.equal(mounted.stored.drafts.proof.submissionPending, true);
});

test("intent conflict cannot be mistaken for success and survives reopening", async () => {
  let postCount = 0;
  const respond = (options) => {
    if (options.method === "GET") throw new Error("conflicting payload cannot be verified by status alone");
    postCount += 1;
    return postCount === 1
      ? { status: 409, body: { error: { code: "intent_conflict", message: "请求标识已用于其他内容。" } } }
      : { status: 200, body: { topicId: 119, postNumber: 1, state: "pending" } };
  };
  const mounted = mountComposer({
    draft: {
      intentId: "proof-intent-03",
      title: "合成证明",
      sourceMarkdown: "正文",
      submissionPending: false
    },
    respond
  });
  mounted.definition.onLoad.call(mounted.page, { mode: "proof" });

  await mounted.definition.submit.call(mounted.page);
  assert.equal(mounted.page.data.submissionPending, true);
  assert.equal(mounted.stored.drafts.proof.submissionConflict, true);
  await mounted.definition.submit.call(mounted.page);
  assert.equal(postCount, 1);
  assert.equal(mounted.page.data.ok, false);
  const reopened = mountComposer({ draft: mounted.stored.drafts.proof, respond });
  reopened.page.onLoad({ mode: "proof" });
  await reopened.page.submit();
  assert.equal(reopened.requests.length, 0);
  assert.match(reopened.page.data.message, /核对/);
  global.wx.showModal = ({ success }) => success({ confirm: true });
  reopened.page.recoverPendingEdit();
  assert.equal(reopened.page.data.sourceMarkdown, "正文");
  assert.equal(reopened.page.data.submissionPending, false);
  assert.notEqual(reopened.page.intentId, "proof-intent-03");
  await reopened.page.submit();
  assert.equal(postCount, 2);
  assert.equal(reopened.page.data.ok, true);
});

test("pending revision recovers the current topic without posting again", async () => {
  const mounted = mountComposer({
    mode: "revise",
    draft: {
      intentId: "revise-intent-01",
      topicId: "117",
      expectedVersion: "2",
      sourceMarkdown: "补充假设后的修订稿。",
      submissionPending: true
    },
    respond(options) {
      assert.equal(options.method, "GET");
      return {
        status: 200,
        body: { found: true, kind: "revision", topicId: 117, postNumber: 1, state: "pending", version: 3 }
      };
    }
  });
  mounted.definition.onLoad.call(mounted.page, { mode: "revise", topicId: "117", expectedVersion: "2" });

  await mounted.definition.submit.call(mounted.page);

  assert.equal(mounted.requests.length, 1);
  assert.equal(mounted.requests[0].url, "http://127.0.0.1:8000/api/v1/me/submissions/revision/revise-intent-01");
  assert.equal(mounted.page.data.ok, true);
  assert.match(mounted.page.data.message, /主题 117/);
  assert.equal(mounted.stored.drafts.revise.submissionPending, undefined);
});

test("pending revision with no server record replays its exact original intent", async () => {
  const mounted = mountComposer({
    mode: "revise",
    draft: {
      intentId: "revise-intent-02",
      topicId: "117",
      expectedVersion: "2",
      sourceMarkdown: "同一份修订稿。",
      submissionPending: true
    },
    respond(options) {
      if (options.method === "GET") return { status: 200, body: { found: false } };
      return { status: 200, body: { topicId: 117, state: "pending", version: 3 } };
    }
  });
  mounted.definition.onLoad.call(mounted.page, { mode: "revise", topicId: "117", expectedVersion: "2" });

  await mounted.definition.submit.call(mounted.page);

  assert.deepEqual(mounted.requests.map((request) => request.method), ["GET", "POST"]);
  assert.equal(mounted.requests[0].url, "http://127.0.0.1:8000/api/v1/me/submissions/revision/revise-intent-02");
  assert.equal(mounted.requests[1].url, "http://127.0.0.1:8000/api/v1/discussions/117/revisions");
  assert.deepEqual(mounted.requests[1].data, {
    sourceMarkdown: "同一份修订稿。",
    expectedVersion: 2,
    intentId: "revise-intent-02"
  });
  assert.equal(mounted.page.data.ok, true);
  assert.equal(mounted.page.data.submissionPending, false);
});

test("revision version conflict after status miss unlocks the draft for refresh", async () => {
  const mounted = mountComposer({
    mode: "revise",
    draft: {
      intentId: "revise-intent-03",
      topicId: "117",
      expectedVersion: "2",
      sourceMarkdown: "旧版本修订稿。",
      submissionPending: true
    },
    respond(options) {
      if (options.method === "GET") return { status: 200, body: { found: false } };
      return {
        status: 409,
        body: { error: { code: "version_conflict", message: "内容已有新版本，请刷新后核对。" } }
      };
    }
  });
  mounted.definition.onLoad.call(mounted.page, { mode: "revise", topicId: "117", expectedVersion: "2" });

  await mounted.definition.submit.call(mounted.page);

  assert.deepEqual(mounted.requests.map((request) => request.method), ["GET", "POST"]);
  assert.equal(mounted.page.data.submissionPending, false);
  assert.equal(mounted.stored.drafts.revise.submissionPending, false);
  assert.match(mounted.page.data.message, /返回「我的发布」刷新/);
});

for (const mode of ['proof', 'question']) {
  test(`${mode}: editing after confirmed submission starts a new intent`, async () => {
    const accepted = new Map();
    const draft = mode === 'proof'
      ? { intentId: 'original-proof', title: '初稿', sourceMarkdown: '原正文' }
      : { intentId: 'original-question', topicId: '102', postNumber: '3', excerpt: '原楼', sourceMarkdown: '原正文' };
    const mounted = mountComposer({ mode, draft, respond(options) {
      const id = options.data.intentId;
      if (!accepted.has(id)) accepted.set(id, { topicId: mode === 'proof' ? 117 + accepted.size : 102,
        postNumber: mode === 'proof' ? 1 : 12 + accepted.size, state: 'published' });
      return { status: 200, body: accepted.get(id) };
    }});
    mounted.page.onLoad({ mode, topicId: '102', postNumber: '3' });
    await mounted.page.submit();
    assert.equal(mounted.page.data.ok, true);
    const first = mounted.page.intentId;
    await mounted.page.submit();
    assert.equal(mounted.requests[1].data.intentId, first, 'unmodified retry reuses original intent');
    mounted.page.edit({ currentTarget: { dataset: { field: 'sourceMarkdown' } }, detail: { value: '原正文' } });
    assert.equal(mounted.page.intentId, first, 'unchanged input does not create a new submission');
    mounted.page.edit({ currentTarget: { dataset: { field: 'sourceMarkdown' } }, detail: { value: '修改后的新正文' } });
    assert.notEqual(mounted.page.intentId, first);
    assert.equal(mounted.page.data.ok, false);
    assert.equal(mounted.page.data.message, '');
    assert.equal(mounted.stored.drafts[mode].intentId, mounted.page.intentId);
    await mounted.page.submit();
    assert.notEqual(mounted.requests[2].data.intentId, first);
    assert.equal(mounted.requests[2].data.sourceMarkdown, '修改后的新正文');
    assert.equal(accepted.size, 2);
  });
}

test('successful revision cannot be silently edited or resubmitted with a stale version', async () => {
  const mounted = mountComposer({ mode: 'revise',
    draft: { intentId: 'revision-done', topicId: '117', expectedVersion: '2', sourceMarkdown: '已提交修订' },
    respond() { return { status: 200, body: { topicId: 117, postNumber: 1, state: 'pending', version: 3 } }; }
  });
  mounted.page.onLoad({ mode: 'revise', topicId: '117', expectedVersion: '2' });
  await mounted.page.submit();
  assert.equal(mounted.page.data.ok, true);
  mounted.page.edit({ currentTarget: { dataset: { field: 'sourceMarkdown' } }, detail: { value: '不应覆盖' } });
  assert.equal(mounted.page.data.sourceMarkdown, '已提交修订');
  await mounted.page.submit();
  assert.equal(mounted.requests.length, 1);
  assert.match(mounted.page.data.message, /返回.*我的/);
});

test('pending or in-flight submission ignores injected edits and preserves its intent', async () => {
  const mounted = mountComposer({ mode: 'question', draft: { intentId: 'pending-original', topicId: '102', postNumber: '3',
    sourceMarkdown: '待确认内容', submissionPending: true }, respond() { throw new Error('unexpected request'); } });
  mounted.page.onLoad({ mode: 'question', topicId: '102', postNumber: '3' });
  mounted.page.edit({ currentTarget: { dataset: { field: 'sourceMarkdown' } }, detail: { value: '不应覆盖' } });
  assert.equal(mounted.page.data.sourceMarkdown, '待确认内容');
  assert.equal(mounted.page.intentId, 'pending-original');
  assert.equal(mounted.page.submissionPending, true);
  assert.equal(mounted.stored.drafts.question.submissionPending, true);
  mounted.page.submissionPending = false;
  mounted.page.data.submitting = true;
  mounted.page.edit({ currentTarget: { dataset: { field: 'sourceMarkdown' } }, detail: { value: '仍不应覆盖' } });
  assert.equal(mounted.page.data.sourceMarkdown, '待确认内容');
  assert.equal(mounted.page.intentId, 'pending-original');
});

test('storage failure before sending preserves input and does not send', async () => {
  const mounted = mountComposer({ mode: 'question', draft: { intentId: 'storage-before', topicId: '102', postNumber: '3',
    sourceMarkdown: '未发送的内容' }, respond() { throw new Error('unexpected network request'); } });
  mounted.page.onLoad({ mode: 'question', topicId: '102', postNumber: '3' });
  global.wx.setStorageSync = () => { throw new Error('storage unavailable'); };
  await mounted.page.submit();
  assert.equal(mounted.requests.length, 0);
  assert.equal(mounted.page.data.sourceMarkdown, '未发送的内容');
  assert.equal(mounted.page.data.submitting, false);
  assert.equal(mounted.page.data.submissionPending, false);
  assert.match(mounted.page.data.message, /保存|存储/);
});

test('storage failure after receipt keeps pending and later verifies the original result', async () => {
  const mounted = mountComposer({ mode: 'question', draft: { intentId: 'storage-after', topicId: '102', postNumber: '3',
    sourceMarkdown: '等待核对的内容' }, respond(options) {
      if (options.method === 'GET') return { status: 200, body: { found: true, kind: 'reply', topicId: 102, postNumber: 12, state: 'published' } };
      return { status: 200, body: { topicId: 102, postNumber: 12, state: 'published' } };
    } });
  mounted.page.onLoad({ mode: 'question', topicId: '102', postNumber: '3' });
  const originalSave = global.wx.setStorageSync;
  let saves = 0;
  global.wx.setStorageSync = (...args) => { if (++saves === 2) throw new Error('storage unavailable'); return originalSave(...args); };
  await mounted.page.submit();
  assert.equal(mounted.page.data.submitting, false);
  assert.equal(mounted.page.data.submissionPending, true);
  assert.equal(mounted.stored.drafts.question.submissionPending, true);
  assert.match(mounted.page.data.message, /存储|保存/);
  global.wx.setStorageSync = originalSave;
  await mounted.page.submit();
  assert.deepEqual(mounted.requests.map(request => request.method), ['POST', 'GET']);
  assert.equal(mounted.page.data.ok, true);
  assert.equal(mounted.page.data.submissionPending, false);
});

test('storage failure while editing keeps the new text and warns', () => {
  const mounted = mountComposer({ draft: { intentId: 'edit-storage', title: '标题', sourceMarkdown: '旧正文' },
    respond() { throw new Error('unexpected request'); } });
  mounted.page.onLoad({ mode: 'proof' });
  const originalSave = global.wx.setStorageSync;
  global.wx.setStorageSync = () => { throw new Error('storage unavailable'); };
  mounted.page.edit({ currentTarget: { dataset: { field: 'sourceMarkdown' } }, detail: { value: '新正文' } });
  assert.equal(mounted.page.data.sourceMarkdown, '新正文');
  assert.match(mounted.page.data.message, /存储|保存/);
  global.wx.setStorageSync = originalSave;
  mounted.page.edit({ currentTarget: { dataset: { field: 'sourceMarkdown' } }, detail: { value: '存储恢复后的正文' } });
  assert.equal(mounted.stored.drafts.proof.sourceMarkdown, '存储恢复后的正文');
  assert.equal(mounted.page.data.message, '');
});

test('conflict with storage failure does not query an unrelated receipt while page stays open', async () => {
  const mounted = mountComposer({ mode: 'question', draft: { intentId: 'conflict-storage', topicId: '102', postNumber: '3',
    sourceMarkdown: '需要核对的内容' }, respond() {
      return { status: 409, body: { error: { code: 'intent_conflict', message: '标识冲突' } } };
    } });
  mounted.page.onLoad({ mode: 'question', topicId: '102', postNumber: '3' });
  const originalSave = global.wx.setStorageSync;
  let saves = 0;
  global.wx.setStorageSync = (...args) => { if (++saves === 2) throw new Error('storage unavailable'); return originalSave(...args); };
  await mounted.page.submit();
  assert.equal(mounted.page.data.submissionConflict, true);
  assert.equal(mounted.page.data.submissionPending, true);
  assert.match(mounted.page.data.message, /不要关闭页面/);
  await mounted.page.submit();
  assert.equal(mounted.requests.length, 1);
  assert.equal(mounted.page.data.ok, false);
  assert.match(mounted.page.data.message, /不要关闭页面/);
  global.wx.setStorageSync = originalSave;
  global.wx.showModal = ({ success }) => success({ confirm: true });
  mounted.page.recoverPendingEdit();
  assert.equal(mounted.page.data.sourceMarkdown, '需要核对的内容');
  assert.equal(mounted.page.data.submissionConflict, false);
  assert.notEqual(mounted.page.intentId, 'conflict-storage');
});

test('failure saving an unsuccessful response leaves the original request pending', async () => {
  const mounted = mountComposer({ mode: 'question', draft: { intentId: 'storage-error-response', topicId: '102', postNumber: '3',
    sourceMarkdown: '保留的原内容' }, respond() {
      return { status: 503, body: { error: { code: 'unavailable', message: '稍后重试' } } };
    } });
  mounted.page.onLoad({ mode: 'question', topicId: '102', postNumber: '3' });
  const originalSave = global.wx.setStorageSync;
  let saves = 0;
  global.wx.setStorageSync = (...args) => { if (++saves === 2) throw new Error('storage unavailable'); return originalSave(...args); };
  await mounted.page.submit();
  assert.equal(mounted.page.data.submitting, false);
  assert.equal(mounted.page.data.submissionPending, true);
  assert.equal(mounted.stored.drafts.question.submissionPending, true);
  assert.equal(mounted.page.data.sourceMarkdown, '保留的原内容');
  assert.equal(mounted.requests.length, 1);
  assert.match(mounted.page.data.message, /存储|保存/);
});
