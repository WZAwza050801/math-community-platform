const { newsSubmissionBody, rememberDraft, readDraft, expireSession } = require("../../utils/client");
const { loadSession, saveSession, request, origin } = require("../../utils/net");

function newIntent() {
  return `news-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

Page({
  data: {
    title: "", summary: "", body: "", sourceName: "", sourceUrl: "",
    message: "", ok: false, signedIn: false, submitting: false, submissionPending: false, submissionConflict: false
  },
  onLoad() {
    const session = loadSession();
    const draft = session.user ? readDraft(session, "news") || {} : {};
    this.owner = session.user ? session.user.forumUserId : null;
    this.server = origin();
    this.epoch = 0;
    this.active = true;
    this.intentId = draft.intentId || newIntent();
    this.conflict = Boolean(draft.submissionConflict);
    this.conflictPersistenceFailed = false;
    this.recoveryDialog = null;
    this.pending = Boolean(draft.submissionPending || this.conflict);
    this.setData({
      signedIn: Boolean(session.user), title: draft.title || "", summary: draft.summary || "",
      body: draft.body || "", sourceName: draft.sourceName || "", sourceUrl: draft.sourceUrl || "",
      submissionPending: this.pending,
      submissionConflict: this.conflict,
      message: this.conflict ? "投稿标识对应了不同稿件，请先核对此前投稿。"
        : this.pending ? "上次投稿结果未确认，重试前会先查询。" : ""
    });
  },
  onShow() {
    this.active = true;
    this.syncOwner();
  },
  onHide() {
    this.active = false;
    this.epoch++;
    this.recoveryDialog = null;
    this.setData({ submitting: false });
  },
  onUnload() {
    this.active = false;
    this.epoch++;
    this.recoveryDialog = null;
  },
  syncOwner() {
    const session = loadSession();
    const owner = session.user ? session.user.forumUserId : null;
    const server = origin();
    if (owner === this.owner && server === this.server) return true;
    this.epoch++;
    this.owner = owner;
    this.server = server;
    this.pending = false;
    this.conflict = false;
    this.conflictPersistenceFailed = false;
    this.recoveryDialog = null;
    this.intentId = newIntent();
    this.setData({
      title: "", summary: "", body: "", sourceName: "", sourceUrl: "",
      signedIn: Boolean(owner), submitting: false, submissionPending: false, submissionConflict: false, ok: false,
      message: "账号或服务已变化，请重新打开投稿页面。"
    });
    return false;
  },
  saveDraft(pending) {
    try {
      const session = loadSession();
      if (!session.user || session.user.forumUserId !== this.owner || origin() !== this.server) return false;
      saveSession(rememberDraft(session, "news", {
        title: this.data.title, summary: this.data.summary, body: this.data.body,
        sourceName: this.data.sourceName, sourceUrl: this.data.sourceUrl,
        intentId: this.intentId, submissionPending: pending, submissionConflict: this.conflict
      }));
      return true;
    } catch (_) {
      return false;
    }
  },
  edit(event) {
    if (!this.syncOwner() || !this.owner || this.pending || this.data.submitting) return;
    if (event.detail.value === this.data[event.currentTarget.dataset.field]) return;
    if (this.data.ok) this.intentId = newIntent();
    this.setData({ [event.currentTarget.dataset.field]: event.detail.value, ok: false, message: "" });
    if (!this.saveDraft(false)) this.setData({ message: "无法保存本机草稿，请检查存储后再提交。" });
  },
  login() {
    wx.navigateTo({ url: "/pages/auth/index?next=" + encodeURIComponent("/pages/news/submit") });
  },
  recoverPendingEdit() {
    if (!this.active || this.data.submitting || !this.pending || this.recoveryDialog) return;
    let session, draft;
    try {
      session = loadSession();
      draft = readDraft(session, "news");
    } catch (_) {
      this.setData({ message: "无法读取本机草稿，请检查存储。" });
      return;
    }
    if (!session.user || !session.token || session.user.forumUserId !== this.owner || origin() !== this.server ||
        !draft || draft.intentId !== this.intentId || draft.submissionPending !== true) return;
    const snapshot = JSON.stringify(draft);
    const epoch = this.epoch;
    const attempt = {};
    this.recoveryDialog = attempt;
    wx.showModal({
      title: "继续编辑待确认稿件？",
      content: "原稿可能已送达编辑，请先核对；再次投稿可能重复。恢复后保留正文，不会自动发送。",
      confirmText: "继续编辑",
      success: (answer) => {
        if (this.recoveryDialog !== attempt) return;
        this.recoveryDialog = null;
        if (!answer.confirm || !this.active || this.epoch !== epoch || this.data.submitting || !this.pending || origin() !== this.server) return;
        try {
          const current = loadSession();
          if (!current.user || current.user.forumUserId !== session.user.forumUserId || current.token !== session.token ||
              current.generation !== session.generation || JSON.stringify(readDraft(current, "news")) !== snapshot) return;
          const intent = newIntent();
          saveSession(rememberDraft(current, "news", { ...draft, intentId: intent, submissionPending: false, submissionConflict: false }));
          this.intentId = intent;
          this.pending = false;
          this.conflict = false;
          this.conflictPersistenceFailed = false;
          this.setData({ submissionPending: false, submissionConflict: false, ok: false, message: "稿件已保留，请核对后再提交。" });
        } catch (_) {
          this.setData({ message: this.conflictPersistenceFailed
            ? "投稿标识冲突且本机记录未能保存，请不要关闭页面；恢复存储后先核对此前稿件。"
            : "本机草稿未能保存，请检查存储后重试。" });
        }
      },
      fail: () => { if (this.recoveryDialog === attempt) this.recoveryDialog = null; }
    });
  },
  async checkPriorSubmission() {
    if (!this.active || this.data.submitting || !this.conflict || this.recoveryDialog || !this.syncOwner()) return;
    const session = loadSession();
    if (!session.user || !session.token) return;
    const server = origin();
    const intent = this.intentId;
    const epoch = ++this.epoch;
    const warning = this.conflictPersistenceFailed ? "本机冲突记录未能保存，请不要关闭页面。" : "";
    this.setData({ submitting: true, message: `正在查询已有稿件编号…${warning}` });
    const result = await request(`/api/v1/me/submissions/news/${encodeURIComponent(intent)}`, { method: "GET" });
    let latest;
    try { latest = loadSession(); } catch (_) { latest = null; }
    if (!this.active || this.epoch !== epoch) return;
    if (origin() !== server || this.intentId !== intent || !this.conflict || !latest || latest.token !== session.token ||
        latest.generation !== session.generation || (latest.user && latest.user.forumUserId) !== session.user.forumUserId) {
      if (latest && this.syncOwner()) this.setData({ submitting: false, message: "登录状态已变化，请重新核对。" });
      else if (!latest) this.setData({ submitting: false, message: `无法读取本机登录状态。${warning}` });
      return;
    }
    if (result.status === 401) {
      try {
        const draft = readDraft(latest, "news");
        if (!draft || draft.intentId !== intent || draft.submissionPending !== true) throw new Error("draft changed");
        const marked = rememberDraft(latest, "news", { ...draft, submissionConflict: true });
        saveSession(expireSession(marked, server));
        this.syncOwner();
        this.setData({ message: "登录已失效，请重新登录后核对此前投稿。" });
      } catch (_) {
        this.setData({ submitting: false, message: `登录已失效，请检查本机存储后重试。${warning}` });
      }
      return;
    }
    const id = result.ok && result.body && result.body.found === true && result.body.kind === "news" &&
      typeof result.body.newsId === "string" && result.body.newsId;
    this.setData({ submitting: false, ok: false, message: id
      ? `已有稿件编号 ${id}；这不能证明当前稿件已提交，请先核对。${warning}`
      : `暂时无法确认已有稿件，请先核对后再操作。${warning}` });
  },
  async submit() {
    if (!this.active || this.data.submitting || this.data.ok || this.recoveryDialog || !this.syncOwner()) return;
    if (this.conflict) {
      this.setData({ message: this.conflictPersistenceFailed
        ? "投稿标识冲突且本机记录未能保存，请不要关闭页面；恢复存储后先核对此前稿件。"
        : "投稿标识对应了不同稿件，请先核对此前投稿。" });
      return;
    }
    const session = loadSession();
    if (!session.user) { this.login(); return; }
    if (!session.user.emailVerified) {
      this.setData({ ok: false, message: "验证邮箱后才能投稿。" });
      return;
    }
    const owner = session.user.forumUserId;
    const token = session.token;
    const generation = session.generation;
    const server = origin();
    const epoch = ++this.epoch;
    const current = () => {
      const latest = loadSession();
      return this.active && this.epoch === epoch && origin() === server &&
        latest.token === token && latest.generation === generation &&
        latest.user && latest.user.forumUserId === owner;
    };
    const stopIfChanged = () => {
      if (current()) return false;
      if (this.active && this.epoch === epoch && this.syncOwner()) {
        this.setData({ submitting: false, message: "登录状态已变化，请重新确认上次投稿结果。" });
      }
      return true;
    };
    const expireIfUnauthorized = (result) => {
      if (result.status !== 401) return false;
      try {
        saveSession(expireSession(loadSession(), server));
        this.syncOwner();
        this.setData({ message: "登录已失效，请重新登录后确认上次投稿。" });
      } catch (_) {
        this.setData({ submitting: false, message: "登录已失效，请检查本机存储后重试。" });
      }
      return true;
    };
    const recovering = this.pending;
    if (!this.saveDraft(true)) {
      this.setData({ message: "无法保存本机投稿记录，尚未发送。请检查存储后重试。" });
      return;
    }
    this.pending = true;
    this.setData({ submitting: true, submissionPending: true, message: "" });
    let result;
    if (recovering) {
      const status = await request(`/api/v1/me/submissions/news/${encodeURIComponent(this.intentId)}`, { method: "GET" });
      if (stopIfChanged()) return;
      if (expireIfUnauthorized(status)) return;
      if (!status.ok || !status.body || (status.body.found !== true && status.body.found !== false)) {
        this.setData({ submitting: false, message: "暂时无法确认上次投稿结果，请稍后重试。" });
        return;
      }
      if (status.body.found === true) {
        if (status.body.kind !== "news" || typeof status.body.newsId !== "string" || !status.body.newsId) {
          this.setData({ submitting: false, message: "投稿回执无法识别，请稍后重试。" });
          return;
        }
        result = status;
      }
    }
    if (!result) {
      result = await request("/api/v1/news/submissions", {
        method: "POST",
        json: newsSubmissionBody({
          title: this.data.title, summary: this.data.summary, body: this.data.body,
          sourceName: this.data.sourceName, sourceUrl: this.data.sourceUrl, intentId: this.intentId
        })
      });
    }
    if (stopIfChanged()) return;
    if (expireIfUnauthorized(result)) return;
    if (!result.ok) {
      if (result.status === 409) {
        this.conflict = true;
        this.pending = true;
        this.conflictPersistenceFailed = !this.saveDraft(true);
        this.setData({ submitting: false, submissionPending: true, submissionConflict: true, ok: false,
          message: this.conflictPersistenceFailed
            ? "投稿标识冲突且本机记录未能保存，请不要关闭页面；恢复存储后先核对此前稿件。"
            : "投稿标识对应了不同稿件，请先核对此前投稿。" });
        return;
      }
      const unknown = result.status === 0 || result.status >= 500;
      if (!unknown && this.saveDraft(false)) this.pending = false;
      this.setData({ submitting: false, submissionPending: this.pending, ok: false,
        message: this.pending ? "投稿结果未确认，请稍后重试。" : ((result.error && result.error.message) || "投稿没有送出。") });
      return;
    }
    if (!result.body || typeof result.body.newsId !== "string" || !result.body.newsId) {
      this.setData({ submitting: false, message: "投稿回执无法识别，请稍后重试。" });
      return;
    }
    if (typeof result.body.duplicate !== "boolean") {
      this.conflict = true;
      this.conflictPersistenceFailed = !this.saveDraft(true);
      this.setData({ submitting: false, submissionConflict: true, ok: false,
        message: `已有稿件编号 ${result.body.newsId}，但无法确认当前稿件是否送出，请先核对。${this.conflictPersistenceFailed ? "本机记录未能保存，请不要关闭页面。" : ""}` });
      return;
    }
    if (result.body.duplicate) {
      const nextIntent = newIntent();
      try {
        const latest = loadSession();
        saveSession(rememberDraft(latest, "news", {
          title: this.data.title, summary: this.data.summary, body: this.data.body,
          sourceName: this.data.sourceName, sourceUrl: this.data.sourceUrl,
          intentId: nextIntent, submissionPending: false, submissionConflict: false
        }));
        this.intentId = nextIntent;
        this.pending = false;
        this.setData({ ok: false, submitting: false, submissionPending: false,
          message: `该来源已有稿件（编号 ${result.body.newsId}），当前内容未作为新稿送出；正文已保留，请核对来源。` });
      } catch (_) {
        this.setData({ ok: false, submitting: false, submissionPending: true,
          message: "该来源已有稿件，当前内容未作为新稿送出；本机草稿未能保存，请检查存储后重试。" });
      }
      return;
    }
    let cleared = false;
    try {
      saveSession(rememberDraft(loadSession(), "news", {}));
      cleared = true;
    } catch (_) { /* The pending record can be confirmed again later. */ }
    this.pending = !cleared;
    this.setData({ ok: true, submitting: false, submissionPending: this.pending,
      message: `已提交给编辑，稿件编号 ${result.body.newsId}。${cleared ? "" : "本机记录未清除，重新打开后可再次确认。"}` });
  }
});
