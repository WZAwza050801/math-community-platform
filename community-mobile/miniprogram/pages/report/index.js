const { reportBody, accountClosurePending } = require("../../utils/client");
const { loadSession, origin, request } = require("../../utils/net");

function ownerOf(session) {
  return session.user && session.user.forumUserId ? String(session.user.forumUserId) : null;
}

function validSaved(saved, topicId, postNumber) {
  return saved && typeof saved === "object" && !Array.isArray(saved) &&
    typeof saved.intentId === "string" && saved.intentId.length > 0 &&
    ["abuse", "spam", "unverified-batch"].includes(saved.ruleCode) &&
    typeof saved.note === "string" && saved.note.trim().length > 0 &&
    saved.topicId === Number(topicId) && saved.postNumber === Number(postNumber);
}

function validDraft(saved, topicId, postNumber) {
  return saved && typeof saved === "object" && !Array.isArray(saved) &&
    typeof saved.intentId === "string" && /^[A-Za-z0-9_-]{8,80}$/.test(saved.intentId) &&
    ["", "abuse", "spam", "unverified-batch"].includes(saved.ruleCode) &&
    typeof saved.note === "string" && saved.topicId === Number(topicId) && saved.postNumber === Number(postNumber);
}

function sameStored(a, b) {
  return a.present === b.present && JSON.stringify(a.value) === JSON.stringify(b.value);
}

function readStored(key) {
  const value = wx.getStorageSync(key);
  if (value === "" || value === null || value === undefined) {
    const info = typeof wx.getStorageInfoSync === "function" ? wx.getStorageInfoSync() : { keys: [] };
    return { value, present: info.keys.includes(key) };
  }
  return { value, present: true };
}

Page({
  data: {
    topicId: "", postNumber: "", ruleCode: "", note: "", message: "", ok: false,
    submitting: false, submissionPending: false, storageCorrupt: false, draftCorrupt: false, draftSaveFailed: false,
    storageReadFailed: false
  },
  onLoad(query) {
    this.active = true;
    this.owner = null;
    this.setData({ topicId: query.topicId || "", postNumber: query.postNumber || "" });
    this.loadOwner();
  },
  onShow() { this.loadOwner(); },
  onUnload() { this.active = false; },
  safeSession() {
    try { return loadSession(); }
    catch (_) {
      this.setData({ storageReadFailed: true, submitting: false,
        message: "无法读取本机账号记录，请检查存储后重试。" });
      return null;
    }
  },
  retryStorage() { this.loadOwner(); },
  loadOwner() {
    const session = this.safeSession();
    if (!session) return false;
    const owner = ownerOf(session);
    const server = origin();
    if (owner === this.owner && session.token === this.ownerToken &&
        session.generation === this.ownerGeneration && server === this.ownerServer && this.ownerLoaded && !this.storageError) {
      if (this.data.storageReadFailed) this.setData({ storageReadFailed: false, message: "本机记录已恢复读取。" });
      return true;
    }
    this.owner = owner;
    this.ownerToken = session.token;
    this.ownerGeneration = session.generation;
    this.ownerServer = server;
    this.ownerLoaded = true;
    this.storageKey = owner && `community.report.pending.${encodeURIComponent(server)}.${encodeURIComponent(owner)}.${encodeURIComponent(this.data.topicId)}.${encodeURIComponent(this.data.postNumber)}`;
    this.draftKey = owner && `community.report.draft.${encodeURIComponent(server)}.${encodeURIComponent(owner)}.${encodeURIComponent(this.data.topicId)}.${encodeURIComponent(this.data.postNumber)}`;
    let saved;
    let present = false;
    let draft = { present: false, value: undefined };
    try {
      if (this.storageKey) {
        const stored = readStored(this.storageKey);
        saved = stored.value;
        present = stored.present;
        draft = readStored(this.draftKey);
      }
      this.storageError = false;
    } catch (_) {
      this.storageError = true;
    }
    const corrupt = present && !validSaved(saved, this.data.topicId, this.data.postNumber);
    const draftCorrupt = draft.present && !validDraft(draft.value, this.data.topicId, this.data.postNumber);
    this.draftSnapshot = draft;
    this.draftIntent = validDraft(draft.value, this.data.topicId, this.data.postNumber) ? draft.value.intentId : null;
    this.pendingBody = validSaved(saved, this.data.topicId, this.data.postNumber) ? saved : null;
    const restored = !this.pendingBody && !corrupt && !draftCorrupt && draft.present ? draft.value : null;
    this.setData({
      ruleCode: this.pendingBody ? this.pendingBody.ruleCode : restored ? restored.ruleCode : "",
      note: this.pendingBody ? this.pendingBody.note : restored ? restored.note : "",
      submissionPending: Boolean(this.pendingBody), storageCorrupt: corrupt, submitting: false, ok: false,
      draftCorrupt, draftSaveFailed: false, storageReadFailed: this.storageError,
      message: this.storageError ? "无法读取本地举报记录，请检查存储后重试。"
        : corrupt ? "本机举报记录已损坏，无法确认上次结果。"
        : this.pendingBody ? "上次举报结果未确认，继续前将先查询。"
        : draftCorrupt ? "本机举报草稿已损坏，请先处理原记录。" : restored ? "已恢复尚未提交的举报草稿。" : ""
    });
    return !this.storageError;
  },
  currentOwner() {
    const session = this.safeSession();
    if (!session) return false;
    return this.active && Boolean(this.owner && this.ownerToken) && ownerOf(session) === this.owner &&
      session.token === this.ownerToken && session.generation === this.ownerGeneration && origin() === this.ownerServer;
  },
  saveDraft() {
    if (this.data.storageReadFailed || !this.currentOwner() || !this.draftKey || this.data.draftCorrupt) return false;
    try {
      const current = readStored(this.draftKey);
      if (!sameStored(current, this.draftSnapshot)) {
        this.setData({ draftCorrupt: true, message: "本机草稿已变化，请重新打开后检查。" });
        return false;
      }
      const intentId = this.draftIntent || `report-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
      const draft = { topicId: Number(this.data.topicId), postNumber: Number(this.data.postNumber),
        ruleCode: this.data.ruleCode, note: this.data.note, intentId };
      if (!validDraft(draft, this.data.topicId, this.data.postNumber)) throw new Error("invalid draft");
      this.draftIntent = intentId;
      wx.setStorageSync(this.draftKey, draft);
      this.draftSnapshot = { present: true, value: draft };
      this.setData({ draftSaveFailed: false });
      return true;
    } catch (_) {
      this.setData({ draftSaveFailed: true, message: "举报草稿未能保存，请先复制说明或检查本机存储。" });
      return false;
    }
  },
  choose(event) {
    if (this.data.storageReadFailed) return;
    if (!this.currentOwner()) { if (!this.data.storageReadFailed) this.loadOwner(); return; }
    const code = event.currentTarget.dataset.code;
    if (!this.data.submitting && !this.data.submissionPending && !this.data.storageCorrupt && !this.data.draftCorrupt && !this.data.ok &&
        ["abuse", "spam", "unverified-batch"].includes(code)) {
      this.setData({ ruleCode: code });
      this.saveDraft();
    }
  },
  edit(event) {
    if (this.data.storageReadFailed) return;
    if (!this.currentOwner()) { if (!this.data.storageReadFailed) this.loadOwner(); return; }
    if (!this.data.submitting && !this.data.submissionPending && !this.data.storageCorrupt && !this.data.draftCorrupt && !this.data.ok &&
        typeof event.detail.value === "string") {
      this.setData({ note: event.detail.value });
      this.saveDraft();
    }
  },
  clearStored(intentId) {
    const saved = wx.getStorageSync(this.storageKey);
    if (saved && saved.intentId === intentId) wx.removeStorageSync(this.storageKey);
  },
  retireMatchingDraft(body) {
    const draft = readStored(this.draftKey);
    if (!draft.present || !validDraft(draft.value, this.data.topicId, this.data.postNumber)) return;
    if (draft.value.intentId !== body.intentId || draft.value.ruleCode !== body.ruleCode ||
        draft.value.note.trim() !== body.note) return;
    wx.removeStorageSync(this.draftKey);
    this.draftSnapshot = readStored(this.draftKey);
    this.draftIntent = null;
  },
  restoreRejectedDraft(body) {
    const draft = readStored(this.draftKey);
    if (draft.present && (!validDraft(draft.value, this.data.topicId, this.data.postNumber) ||
        draft.value.intentId !== body.intentId || draft.value.ruleCode !== body.ruleCode ||
        draft.value.note.trim() !== body.note)) throw new Error("another draft exists");
    if (!draft.present) wx.setStorageSync(this.draftKey, { ...body });
    this.draftSnapshot = readStored(this.draftKey);
    this.draftIntent = body.intentId;
  },
  discardDraft() {
    if (this.data.storageReadFailed || this.data.submitting || this.data.submissionPending || !this.currentOwner() || !this.draftKey) return;
    const key = this.draftKey;
    const session = this.safeSession();
    if (!session) return;
    const server = origin();
    let snapshot;
    try {
      snapshot = readStored(key);
      if (!sameStored(snapshot, this.draftSnapshot)) {
        this.setData({ message: "本机草稿已变化，请重新打开后检查。" });
        return;
      }
    } catch (_) { this.setData({ message: "无法读取本机草稿，请检查存储。" }); return; }
    wx.showModal({
      title: "清除未提交的举报草稿？",
      content: "清除后无法恢复这份本机草稿。",
      confirmText: "确认清除",
      success: (answer) => {
        if (!answer.confirm || !this.active) return;
        const now = this.safeSession();
        if (!now) return;
        if (ownerOf(now) !== this.owner || now.token !== session.token || now.generation !== session.generation ||
            origin() !== server || this.draftKey !== key) { this.loadOwner(); return; }
        try {
          if (!sameStored(readStored(key), snapshot)) {
            this.setData({ draftCorrupt: true, message: "本机草稿已变化，请重新打开后检查。" });
            return;
          }
          if (snapshot.present) wx.removeStorageSync(key);
          this.draftSnapshot = readStored(key);
          this.draftIntent = null;
          this.setData({ ruleCode: "", note: "", draftCorrupt: false, draftSaveFailed: false,
            message: "未提交的举报草稿已清除。" });
        } catch (_) { this.setData({ message: "草稿未能清除，请检查本机存储。" }); }
      }
    });
  },
  discard() {
    if (this.data.storageReadFailed || this.data.submitting || (!this.data.submissionPending && !this.data.storageCorrupt)) return;
    const session = this.safeSession();
    if (!session) return;
    if (!this.active || !this.owner || ownerOf(session) !== this.owner ||
        session.token !== this.ownerToken || session.generation !== this.ownerGeneration) {
      this.loadOwner();
      return;
    }
    const key = this.storageKey;
    const server = origin();
    let snapshot;
    try { snapshot = JSON.stringify(wx.getStorageSync(key)); }
    catch (_) { this.setData({ message: "无法读取本地举报记录，请稍后重试。" }); return; }
    wx.showModal({
      title: "清除本机举报记录？",
      content: "这不会撤回可能已受理的举报。清除后无法继续确认原结果，再次提交可能产生重复举报。",
      confirmText: "清除记录",
      success: (answer) => {
        if (!answer.confirm || !this.active) return;
        const now = this.safeSession();
        if (!now) return;
        if (ownerOf(now) !== this.owner || now.token !== session.token ||
            now.generation !== session.generation || origin() !== server || this.storageKey !== key) {
          this.loadOwner();
          return;
        }
        try {
          if (JSON.stringify(wx.getStorageSync(key)) !== snapshot) {
            this.ownerLoaded = false;
            this.loadOwner();
            this.setData({ message: "记录已变化，请重新确认。" });
            return;
          }
          wx.removeStorageSync(key);
          this.pendingBody = null;
          this.ownerLoaded = false;
          this.loadOwner();
          this.setData({ message: "本机记录已清除。请确认原举报情况后再提交。" });
        } catch (_) { this.setData({ message: "本机记录未能清除，请检查存储后重试。" }); }
      }
    });
  },
  async submit() {
    if (this.data.submitting || this.data.ok) return;
    if (!this.loadOwner()) return;
    const session = this.safeSession();
    if (!session) return;
    const owner = ownerOf(session);
    if (!owner || !session.token) {
      wx.navigateTo({ url: "/pages/auth/index" });
      return;
    }
    if (accountClosurePending(origin(), owner)) {
      this.setData({ message: "账号注销处理中或已注销，请确认账号状态后再操作。" });
      return;
    }
    if (this.storageError || this.data.storageCorrupt || (!this.pendingBody && this.data.draftCorrupt)) {
      this.setData({ message: "无法读取本地举报记录，请检查存储后重试。" });
      return;
    }
    if (!this.pendingBody) {
      try {
        const stored = readStored(this.storageKey);
        const saved = stored.value;
        if (stored.present && !validSaved(saved, this.data.topicId, this.data.postNumber)) {
          this.setData({ storageCorrupt: true, message: "本机举报记录已损坏，无法确认上次结果。" });
          return;
        }
        if (validSaved(saved, this.data.topicId, this.data.postNumber)) {
          this.pendingBody = saved;
          this.setData({ ruleCode: saved.ruleCode, note: saved.note, submissionPending: true });
        }
      } catch (_) {
        this.setData({ message: "无法读取本地举报记录，请检查存储后重试。" });
        return;
      }
    }
    if (!this.pendingBody && (!this.data.ruleCode || !this.data.note.trim())) {
      this.setData({ message: "请选择举报原因并填写说明。" });
      return;
    }
    const token = session.token;
    const generation = session.generation;
    const server = origin();
    const current = () => {
      const now = this.safeSession();
      if (!now) return false;
      const valid = this.active && ownerOf(now) === owner && now.token === token && now.generation === generation && origin() === server;
      if (!valid && this.active) this.loadOwner();
      return valid;
    };
    const recovering = Boolean(this.pendingBody);
    if (!recovering) {
      if (!this.saveDraft()) return;
      const body = reportBody({
        topicId: this.data.topicId, postNumber: this.data.postNumber,
        ruleCode: this.data.ruleCode, note: this.data.note.trim(),
        intentId: this.draftIntent
      });
      try {
        wx.setStorageSync(this.storageKey, body);
      } catch (_) {
        this.setData({ message: "无法保存待确认记录，举报尚未发送。请检查存储后重试。" });
        return;
      }
      this.pendingBody = body;
    }
    this.setData({ submitting: true, submissionPending: true, message: "正在确认举报…" });
    try { this.retireMatchingDraft(this.pendingBody); }
    catch (_) {
      this.setData({ submitting: false, message: "本机草稿未能安全整理，举报尚未发送，请检查存储后重试。" });
      return;
    }
    let result;
    if (recovering) {
      try { result = await request(`/api/v1/me/submissions/report/${encodeURIComponent(this.pendingBody.intentId)}`, { method: "GET" }); }
      catch (_) { this.setData({ submitting: false, storageReadFailed: true, message: "无法确认本机记录或请求结果，请检查后重试。" }); return; }
      if (!current()) return;
      if (!result.ok || !result.body || (result.body.found !== true && result.body.found !== false)) {
        this.setData({ submitting: false, message: "暂时无法确认上次举报，请联网后重试。" });
        return;
      }
      if (result.body.found === false) result = null;
    }
    if (!result && accountClosurePending(server, owner)) {
      this.setData({ submitting: false, message: "账号注销处理中或已注销，请确认账号状态后再操作。" });
      return;
    }
    if (!result) {
      try { result = await request("/api/v1/reports", { method: "POST", json: this.pendingBody }); }
      catch (_) { this.setData({ submitting: false, storageReadFailed: true, message: "无法确认本机记录或请求结果，请检查后重试。" }); return; }
    }
    if (!current()) return;
    if (!result.ok) {
      if (!recovering && result.status >= 400 && result.status < 500 && result.status !== 409) {
        try {
          this.restoreRejectedDraft(this.pendingBody);
          this.clearStored(this.pendingBody.intentId);
          this.pendingBody = null;
        } catch (_) { /* Keep the original request for safety. */ }
      }
      this.setData({ submitting: false, submissionPending: Boolean(this.pendingBody), ok: false,
        message: this.pendingBody ? "举报结果尚未确认，请保持内容并重试。" : (result.error && result.error.message) || "举报没有提交。" });
      return;
    }
    if (!result.body || !result.body.reportId) {
      this.setData({ submitting: false, message: "举报结果无法识别，请稍后重试。" });
      return;
    }
    try { this.clearStored(this.pendingBody.intentId); } catch (_) { /* A later query safely confirms receipt again. */ }
    this.pendingBody = null;
    this.setData({ submitting: false, submissionPending: false, ok: true, message: `已受理 ${result.body.reportId}。风评没有因此变化。` });
  }
});
