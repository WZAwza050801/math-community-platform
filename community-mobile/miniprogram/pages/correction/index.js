const { rememberDraft, readDraft } = require('../../utils/client');
const { loadSession, saveSession, request, origin } = require('../../utils/net');
const { previewBlocks } = require('../../utils/read_model');
function readSession() {
  const raw = wx.getStorageSync('community.session');
  if (raw) {
    let value;
    try { value = JSON.parse(raw); } catch (_) { throw new Error('invalid session'); }
    if (!value || typeof value !== 'object' || Array.isArray(value) ||
        !Number.isSafeInteger(value.generation) || value.generation < 0 ||
        Boolean(value.token) !== Boolean(value.user) ||
        (value.user && (!value.user.forumUserId || typeof value.user !== 'object'))) throw new Error('invalid session');
    if (!value.token || (value.server && value.server === origin())) return value;
  }
  return loadSession();
}
async function safeRequest(path, options) {
  try { return await request(path, options); }
  catch (_) { return { ok: false, status: 0, body: {}, error: { message: '本机登录状态或网络暂不可用。' } }; }
}

let sequence = 0;
const positive = (value) => Number.isSafeInteger(Number(value)) && Number(value) > 0;
const strictPositive = (value) => Number.isSafeInteger(value) && value > 0;
const intent = () => `correction-${Date.now().toString(36)}-${(++sequence).toString(36)}`;
const draftValue = (session) => {
  if (session.drafts === undefined) return {};
  if (!session.drafts || typeof session.drafts !== 'object' || Array.isArray(session.drafts)) return '__invalid_drafts__';
  const value = readDraft(session, 'correction');
  return value === undefined ? {} : value;
};
const nonempty = (draft) => draft && typeof draft === 'object' && Object.keys(draft).length > 0;
const validDraft = (draft) => nonempty(draft) && strictPositive(draft.topicId) && strictPositive(draft.postNumber) &&
  strictPositive(draft.expectedVersion) && typeof draft.sourceMarkdown === 'string' && typeof draft.reason === 'string' &&
  typeof draft.intentId === 'string' && /^[A-Za-z0-9_-]{8,80}$/.test(draft.intentId) &&
  typeof draft.submissionPending === 'boolean';

Page({
  data: { topicId: null, postNumber: null, sourceMarkdown: '', reason: '', expectedVersion: null,
    ready: false, busy: false, submissionPending: false, done: false, hasDraft: false, message: '', history: [], historyState: 'idle',
    preview: null, previewStatus: '', previewLoading: false },

  async onLoad(query) {
    this.visible = true;
    this.epoch = (this.epoch || 0) + 1;
    this.server = origin();
    let session;
    try { session = readSession(); } catch (_) { this.setData({ message: '无法读取本机登录状态。' }); return; }
    if (!session.user || !session.token || !session.user.forumUserId) {
      this.setData({ message: '请先登录，再打开楼层更正。' }); return;
    }
    this.owner = session.user.forumUserId;
    if (query.history === '1') void this.refreshHistory();
    const draft = draftValue(session);
    this.savedDraft = JSON.stringify(draft);
    if (!draft || typeof draft !== 'object' || Array.isArray(draft)) {
      this.setData({ message: '本机更正草稿无法核对，原数据已保留。' }); return;
    }
    if (nonempty(draft)) {
      if (!validDraft(draft)) { this.setData({ message: '本机更正草稿无法核对，原数据已保留。' }); return; }
      if ((query.topicId || query.postNumber) &&
          (Number(query.topicId) !== Number(draft.topicId) || Number(query.postNumber) !== Number(draft.postNumber))) {
        this.setData({ message: '已有其他楼层的更正草稿，请从「我的楼层更正」继续原草稿。' }); return;
      }
      this.intentId = draft.intentId;
      this.setData({ ...draft, ready: true, hasDraft: true, message: draft.submissionPending ? '上次提交结果未确认，请查询后继续。' : '已恢复本机更正草稿。' });
      return;
    }
    if (!query.topicId && !query.postNumber) {
      this.setData({ message: query.history === '1' ? '' : '暂无本机更正草稿。可查看已提交的更正记录。' }); return;
    }
    if (!positive(query.topicId) || !positive(query.postNumber)) {
      this.setData({ message: '楼层链接无效，请返回原讨论。' }); return;
    }
    const topicId = Number(query.topicId), postNumber = Number(query.postNumber);
    const token = session.token, generation = session.generation, epoch = this.epoch;
    this.setData({ topicId, postNumber, message: '正在核对原楼…' });
    const result = await safeRequest(`/api/v1/discussions/${topicId}?postNumber=${postNumber}`, { method: 'GET' });
    if (!this.current(token, generation, epoch)) {
      if (this.visible && this.epoch === epoch) this.ensureOwner();
      return;
    }
    if (!result.ok) { this.setData({ message: '原楼暂时无法读取，请重试。' }); return; }
    const post = result.ok && result.body && result.body.targetState === 'visible' && Array.isArray(result.body.posts)
      ? result.body.posts.find((item) => item.postNumber === postNumber) : null;
    if (!post || !post.author || post.author.handle !== session.user.handle || !strictPositive(post.version) ||
        typeof post.sourceMarkdown !== 'string') {
      this.setData({ message: '原楼不可用、不是本人楼层，或当前服务不支持更正。' }); return;
    }
    // A second editor may have saved while the public floor was loading.
    try {
      if (JSON.stringify(draftValue(readSession())) !== this.savedDraft) {
        this.setData({ message: '本机草稿已变化，请重新打开。' }); return;
      }
    } catch (_) { this.setData({ message: '本机草稿暂时无法读取，请重试。' }); return; }
    this.intentId = intent();
    this.setData({ expectedVersion: post.version, sourceMarkdown: post.sourceMarkdown, reason: '', ready: true, message: '' });
  },

  onShow() {
    this.visible = true;
    if (this.owner && !this.ensureOwner()) return;
    else {
      if (this.data.busy) this.setData({ busy: false, message: '操作已中断，请先核对上次提交。' });
      if (this.data.historyState === 'loading') this.setData({ historyState: 'idle' });
    }
  },
  onHide() { this.visible = false; this.epoch += 1; this.clearPreview(); },
  onUnload() { this.visible = false; this.epoch += 1; this.clearPreview(); },
  sameOwner() {
    try { const s = readSession(); return origin() === this.server && s.user && s.user.forumUserId === this.owner && Boolean(s.token); }
    catch (_) { return false; }
  },
  ensureOwner() {
    try {
      const s = readSession();
      if (origin() === this.server && s.user && s.user.forumUserId === this.owner && s.token) return true;
      this.invalidate();
    } catch (_) { this.setData({ message: '本机登录状态暂时无法读取，页面内容已保留。' }); }
    return false;
  },
  current(token, generation, epoch) {
    try {
      const s = readSession();
      return this.visible && this.epoch === epoch && origin() === this.server && s.token === token &&
        s.generation === generation && s.user && s.user.forumUserId === this.owner;
    } catch (_) { return false; }
  },
  invalidate() {
    this.epoch += 1;
    this.setData({ ready: false, busy: false, hasDraft: false, sourceMarkdown: '', reason: '', history: [], historyState: 'idle',
      message: '账号或服务已变化，请重新打开。原草稿仍归原账号。' });
    this.clearPreview();
  },
  retryFloor() {
    if (!this.visible || !this.sameOwner() || this.data.ready || this.data.busy ||
        !positive(this.data.topicId) || !positive(this.data.postNumber)) return;
    void this.onLoad({ topicId: this.data.topicId, postNumber: this.data.postNumber });
  },
  clearPreview() {
    this.previewSequence = (this.previewSequence || 0) + 1;
    this.setData({ preview: null, previewStatus: '', previewLoading: false });
  },
  async preview() {
    if (!this.visible || !this.data.ready || this.data.previewLoading || !this.ensureOwner()) return;
    let session;
    try { session = readSession(); } catch (_) { this.setData({ message: '本机登录状态暂时无法读取，页面内容已保留。' }); return; }
    const epoch = this.epoch, source = this.data.sourceMarkdown;
    const sequence = this.previewSequence = (this.previewSequence || 0) + 1;
    this.setData({ preview: null, previewStatus: '', previewLoading: true });
    const result = await safeRequest('/api/v1/content/preview', { method: 'POST', json: { sourceMarkdown: source } });
    if (!this.current(session.token, session.generation, epoch) || this.previewSequence !== sequence || this.data.sourceMarkdown !== source) {
      if (this.visible && this.epoch === epoch && this.previewSequence === sequence) { this.clearPreview(); this.ensureOwner(); }
      return;
    }
    const blocks = result.ok ? previewBlocks(source, result.body && result.body.blocks) : null;
    this.setData({ preview: blocks, previewLoading: false, previewStatus: blocks ? '仅供核对，尚未发表。' : '预览暂不可用，正文已保留。' });
  },
  snapshot(pending) {
    return { topicId: Number(this.data.topicId), postNumber: Number(this.data.postNumber),
      expectedVersion: Number(this.data.expectedVersion), sourceMarkdown: this.data.sourceMarkdown,
      reason: this.data.reason, intentId: this.intentId, submissionPending: pending };
  },
  persist(draft) {
    const session = readSession();
    if (!this.sameOwner() || JSON.stringify(draftValue(session)) !== this.savedDraft) throw new Error('draft changed');
    saveSession(rememberDraft(session, 'correction', draft));
    this.savedDraft = JSON.stringify(draft);
    this.setData({ hasDraft: nonempty(draft) });
  },
  edit(event) {
    if (!this.ensureOwner()) return;
    if (!this.data.ready || this.data.busy || this.data.submissionPending || this.data.done) return;
    const field = event.currentTarget.dataset.field;
    if (!['sourceMarkdown', 'reason'].includes(field) || typeof event.detail.value !== 'string') return;
    if (field === 'sourceMarkdown') this.clearPreview();
    this.setData({ [field]: event.detail.value });
    try { this.persist(this.snapshot(false)); this.setData({ message: '' }); }
    catch (_) { this.setData({ message: '草稿未能保存或已在其他页面更改，请保留当前内容并核对。' }); }
  },
  async submit() {
    if (!this.ensureOwner()) return;
    if (!this.visible || !this.data.ready || this.data.busy || this.data.done) return;
    if (!this.data.sourceMarkdown.trim() || !this.data.reason.trim() || this.data.sourceMarkdown.length > 50000 || this.data.reason.length > 500) {
      this.setData({ message: '请填写更正正文和理由。' }); return;
    }
    let session;
    try { session = readSession(); } catch (_) { this.setData({ message: '本机登录状态暂时无法读取，页面内容已保留。' }); return; }
    if (!session.user.emailVerified) { this.setData({ message: '验证邮箱后才能提交更正。' }); return; }
    const epoch = this.epoch, token = session.token, generation = session.generation;
    const stopped = () => {
      if (this.current(token, generation, epoch)) return false;
      if (this.visible && this.epoch === epoch) {
        if (this.ensureOwner()) this.setData({ message: '登录状态已变化，请先核对上次提交。' });
        this.setData({ busy: false });
      }
      return true;
    };
    const recovering = this.data.submissionPending;
    this.setData({ busy: true, message: '' });
    if (!recovering) {
      const capability = await safeRequest('/api/v1/capabilities', { method: 'GET' });
      if (stopped()) return;
      if (!capability.ok || !capability.body || capability.body.postCorrection !== true) {
        this.setData({ busy: false, message: '当前服务尚不能确认支持楼层更正，草稿已保留。' }); return;
      }
      try { this.persist(this.snapshot(true)); }
      catch (_) { this.setData({ busy: false, message: '无法保存提交记录，本次未发送；请检查本机草稿。' }); return; }
      this.setData({ submissionPending: true });
    }
    let result;
    if (recovering) {
      result = await safeRequest(`/api/v1/me/submissions/correction/${encodeURIComponent(this.intentId)}`, { method: 'GET' });
      if (stopped()) return;
      if (!result.ok || !result.body || typeof result.body.found !== 'boolean') {
        this.setData({ busy: false, message: '暂时无法核对上次提交，草稿已保留。' }); return;
      }
      if (result.body.found === false) result = null;
    }
    if (!result) {
      result = await safeRequest(`/api/v1/discussions/${this.data.topicId}/posts/${this.data.postNumber}/corrections`, {
        method: 'POST', json: { sourceMarkdown: this.data.sourceMarkdown, reason: this.data.reason,
          expectedVersion: Number(this.data.expectedVersion), intentId: this.intentId }
      });
      if (stopped()) return;
    }
    if (!result.ok) {
      const conflict = result.status === 409 && result.error && ['version_conflict', 'correction_pending'].includes(result.error.code);
      const definitive = result.status > 0 && result.status < 500 && (result.status !== 409 || conflict);
      if (definitive) {
        try { this.persist(this.snapshot(false)); this.setData({ submissionPending: false }); }
        catch (_) { this.setData({ busy: false, message: '本机记录未能保存，请先核对上次提交。' }); return; }
      }
      this.setData({ busy: false, message: definitive ? ((result.error && result.error.message) || '提交未完成，草稿已保留。')
        : '提交结果尚未确认或存在冲突，请先查询并核对，草稿已保留。' });
      return;
    }
    const body = result.body || {};
    if ((body.found === true && body.kind !== 'correction') || !strictPositive(body.correctionId) ||
        body.topicId !== Number(this.data.topicId) || body.postNumber !== Number(this.data.postNumber) ||
        !['pending', 'published', 'returned'].includes(body.state) || !strictPositive(body.version) ||
        body.version < Number(this.data.expectedVersion) ||
        (body.state === 'published' && body.version <= Number(this.data.expectedVersion))) {
      this.setData({ busy: false, message: '提交回执无法核对，草稿已保留。' }); return;
    }
    try { this.persist({}); }
    catch (_) { this.setData({ busy: false, message: '已收到回执，但本机记录未能保存；请再次查询。' }); return; }
    const label = { pending: '待审，原楼保持不变', published: '已公开', returned: '已退回，请查看更正记录' }[body.state];
    this.setData({ busy: false, submissionPending: false, done: true, message: `${label}。讨论 ${body.topicId} 第 ${body.postNumber} 楼。` });
  },
  async refreshHistory() {
    if (!this.visible || this.data.historyState === 'loading' || !this.ensureOwner()) return;
    let s;
    try { s = readSession(); } catch (_) { this.setData({ historyState: 'error' }); return; }
    const epoch = this.epoch;
    this.setData({ history: [], historyState: 'loading' });
    const result = await safeRequest('/api/v1/me/corrections', { method: 'GET' });
    if (!this.current(s.token, s.generation, epoch)) {
      if (this.visible && this.epoch === epoch) { this.setData({ historyState: 'error' }); this.ensureOwner(); }
      return;
    }
    const items = result.body && result.body.items;
    if (!result.ok || !Array.isArray(items)) { this.setData({ historyState: 'error' }); return; }
    const labels = { pending: '待审核', published: '已发布', returned: '已退回' };
    this.setData({ historyState: 'ready', history: items.filter((item) => item && strictPositive(item.correctionId) &&
      strictPositive(item.topicId) && strictPositive(item.postNumber)).map((item) => ({ correctionId: item.correctionId,
        topicId: item.topicId, postNumber: item.postNumber, label: labels[item.state] || '状态待核对',
        reason: typeof item.reason === 'string' ? item.reason : '',
        reviewReason: typeof item.reviewReason === 'string' ? item.reviewReason : '',
        sourceMarkdown: typeof item.sourceMarkdown === 'string' ? item.sourceMarkdown : '' })) });
  },
  discardDraft() {
    if (!this.visible || !this.ensureOwner() || this.data.busy) return;
    let session;
    try { session = readSession(); if (!nonempty(draftValue(session))) return; }
    catch (_) { this.setData({ message: '本机草稿暂时无法读取，页面内容已保留。' }); return; }
    const epoch = this.epoch, snapshot = this.savedDraft;
    wx.showModal({ title: '放弃本机更正草稿？',
      content: this.data.submissionPending ? '上次提交可能已经生效，请先查询更正记录。放弃草稿不会撤回已经提交的更正。' : '放弃后本机草稿无法恢复，已提交的更正不会撤回。',
      confirmText: '确认放弃',
      success: (answer) => {
        if (!answer.confirm || !this.current(session.token, session.generation, epoch) || this.data.busy || this.savedDraft !== snapshot) return;
        try { this.persist({}); }
        catch (_) { this.setData({ message: '无法清除草稿，原内容仍保留。' }); return; }
        this.setData({ ready: false, submissionPending: false, done: false, sourceMarkdown: '', reason: '',
          message: '本机草稿已放弃。若曾提交，请在更正记录中核对。' });
      }
    });
  },
  openFloor(event) {
    const topic = Number(event.currentTarget.dataset.topic), floor = Number(event.currentTarget.dataset.floor);
    if (!this.sameOwner() || !this.visible || !positive(topic) || !positive(floor)) return;
    if (!this.data.history.some((item) => item.topicId === topic && item.postNumber === floor)) return;
    wx.navigateTo({ url: `/pages/discussion/detail?topicId=${topic}&postNumber=${floor}` });
  }
});
