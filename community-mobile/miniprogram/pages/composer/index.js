const { proofBody, questionBody, rememberDraft, readDraft } = require("../../utils/client");
const { loadSession, saveSession, request, origin } = require("../../utils/net");
const { previewBlocks } = require("../../utils/read_model");

let intentSequence = 0;
const topicKinds = ["", "discussion", "proof_attempt", "new_question"];
function newIntent(prefix) {
  return `${prefix}-${Date.now().toString(36)}-${(++intentSequence).toString(36)}`;
}

function validFloor(value) {
  return Number.isSafeInteger(Number(value)) && Number(value) > 0;
}

Page({
  data: {
    mode: "proof",
    heading: "发表主题",
    hint: "提出新问题、分享证明或展开讨论。新问题可先发主题，再由编辑编目关联。专题先审时，提交后只在「我的」里显示待审。",
    communityId: "number-theory",
    problemUid: "",
    topicKind: "",
    topicKindIndex: 0,
    topicKindLabels: ["暂不标注", "普通讨论", "证明尝试", "新问题"],
    topicId: "",
    postNumber: "",
    excerpt: "",
    title: "",
    sourceMarkdown: "",
    message: "",
    ok: false,
    submitting: false,
    submissionPending: false,
    submissionConflict: false,
    previewBlocks: null,
    previewStatus: "",
    previewLoading: false
  },
  onLoad(query) {
    const mode = query.mode === "question" || query.mode === "revise" ? query.mode : "proof";
    const session = loadSession();
    const draft = readDraft(session, mode) || {};
    const originalQuestion = mode === "question" && draft.intentId && draft.sourceMarkdown && draft.topicId && draft.postNumber;
    const useDraftTarget = Boolean(draft.submissionPending || originalQuestion);
    this.draftOwner = session.user ? session.user.forumUserId : null;
    this.draftServer = origin();
    this.composerEpoch = 0;
    this.previewSequence = 0;
    this.previewVisible = true;
    this.recoveryDialog = null;
    this.intentId = draft.intentId || newIntent(mode);
    this.submissionConflict = Boolean(draft.submissionConflict);
    this.conflictPersistenceFailed = false;
    this.submissionPending = Boolean(draft.submissionPending || this.submissionConflict);
    this.setData({
      mode,
      heading: mode === "question" ? "提出质疑" : mode === "revise" ? "修订后退回稿" : "发表主题",
      hint: mode === "question"
        ? "引用原楼后写下质疑。未修改内容的重复提交不会重复发表。"
        : mode === "revise"
          ? "保留退回理由可见。修订后重新进入审核，原主题编号不变。"
          : "提出新问题、分享证明或展开讨论。新问题可先发主题，再由编辑编目关联。专题先审时，提交后只在「我的」里显示待审。",
      expectedVersion: draft.submissionPending
        ? draft.expectedVersion || query.expectedVersion || ""
        : query.expectedVersion || draft.expectedVersion || "",
      communityId: query.communityId || draft.communityId || "number-theory",
      problemUid: query.problemUid || draft.problemUid || "",
      topicKind: typeof draft.topicKind === "string" ? draft.topicKind : "",
      topicKindIndex: Math.max(0, topicKinds.indexOf(draft.topicKind || "")),
      topicId: useDraftTarget
        ? draft.topicId || ""
        : query.topicId || draft.topicId || "",
      postNumber: mode === "question" && useDraftTarget ? draft.postNumber || "" : query.postNumber || "",
      excerpt: mode === "question" && useDraftTarget ? draft.excerpt || "" : query.excerpt ? decodeURIComponent(query.excerpt) : draft.excerpt || "",
      title: draft.title || "",
      sourceMarkdown: draft.sourceMarkdown || "",
      submissionPending: this.submissionPending,
      submissionConflict: this.submissionConflict,
      message: this.submissionConflict ? "提交标识对应了不同内容。请先在「我的」核对，再选择继续编辑。"
        : this.submissionPending ? "上次提交结果未确认。重试前会先查询。" : ""
    });
  },
  onShow() {
    this.previewVisible = true;
    this.syncOwner();
  },
  onHide() {
    this.previewVisible = false;
    this.recoveryDialog = null;
    this.clearPreview();
  },
  onUnload() {
    this.previewVisible = false;
    this.recoveryDialog = null;
    this.clearPreview();
  },
  clearPreview() {
    this.previewSequence = (this.previewSequence || 0) + 1;
    this.setData({ previewBlocks: null, previewStatus: "", previewLoading: false });
  },
  async preview() {
    if (!this.syncOwner() || this.data.previewLoading) return;
    const source = this.data.sourceMarkdown;
    const session = loadSession();
    const server = origin();
    const epoch = this.composerEpoch;
    const sequence = ++this.previewSequence;
    this.setData({ previewBlocks: null, previewStatus: "", previewLoading: true });
    const result = await request("/api/v1/content/preview", { method: "POST", json: { sourceMarkdown: source } });
    const current = loadSession();
    if (!this.previewVisible || this.previewSequence !== sequence || this.composerEpoch !== epoch ||
        this.data.sourceMarkdown !== source || origin() !== server || current.token !== session.token ||
        current.generation !== session.generation ||
        (current.user && current.user.forumUserId) !== (session.user && session.user.forumUserId)) return;
    const blocks = result.ok ? previewBlocks(source, result.body.blocks) : null;
    this.setData({
      previewLoading: false,
      previewBlocks: blocks,
      previewStatus: blocks ? "仅供核对，尚未发表。" : "预览暂不可用，正文已保留。"
    });
  },
  syncOwner() {
    const session = loadSession();
    const owner = session.user ? session.user.forumUserId : null;
    const server = origin();
    if (owner === this.draftOwner && server === this.draftServer) return true;
    this.clearPreview();
    this.composerEpoch = (this.composerEpoch || 0) + 1;
    this.draftOwner = owner;
    this.draftServer = server;
    this.intentId = newIntent(this.data.mode);
    this.submissionPending = false;
    this.submissionConflict = false;
    this.conflictPersistenceFailed = false;
    this.setData({
      title: "", sourceMarkdown: "", excerpt: "", problemUid: "", topicKind: "", topicKindIndex: 0,
      submitting: false, submissionPending: false, submissionConflict: false, ok: false,
      message: "账号或服务已变化，请重新打开要编辑的内容。"
    });
    return false;
  },
  chooseTopicKind(event) {
    const index = Number(event.detail.value);
    if (!Number.isInteger(index) || index < 0 || index >= topicKinds.length) return;
    this.edit({ currentTarget: { dataset: { field: "topicKind" } }, detail: { value: topicKinds[index] } });
  },
  edit(event) {
    if (!this.syncOwner()) return;
    if (this.data.submitting || this.submissionPending || (this.data.ok && this.data.mode === "revise")) return;
    const field = event.currentTarget.dataset.field;
    const value = event.detail.value;
    if (value === this.data[field]) return;
    if (this.data.ok) {
      this.intentId = newIntent(this.data.mode);
      this.setData({ ok: false, message: "" });
    }
    if (field === "sourceMarkdown") this.clearPreview();
    this.setData({ [field]: value, ...(field === "topicKind" ? { topicKindIndex: topicKinds.indexOf(value) } : {}) });
    const session = rememberDraft(loadSession(), this.data.mode, {
      intentId: this.intentId,
      title: field === "title" ? value : this.data.title,
      sourceMarkdown: field === "sourceMarkdown" ? value : this.data.sourceMarkdown,
      problemUid: field === "problemUid" ? value : this.data.problemUid,
      ...(this.data.mode === "proof" ? { topicKind: this.data.topicKind } : {}),
      communityId: this.data.communityId,
      topicId: this.data.topicId,
      postNumber: this.data.postNumber,
      expectedVersion: this.data.expectedVersion,
      excerpt: this.data.excerpt,
      submissionPending: false
    });
    this.submissionPending = false;
    try {
      saveSession(session);
      if (this.data.message === "本机草稿未能保存，正文仍在当前页面；请检查存储后重试。") {
        this.setData({ message: "" });
      }
    } catch (_) {
      this.setData({ message: "本机草稿未能保存，正文仍在当前页面；请检查存储后重试。" });
    }
  },
  recoverPendingEdit() {
    if (!this.previewVisible || this.recoveryDialog || this.data.submitting || !this.submissionPending) return;
    const server = origin();
    if (server !== this.draftServer) return;
    let session, draft;
    try {
      session = loadSession();
      draft = readDraft(session, this.data.mode);
    } catch (_) {
      this.setData({ message: "无法读取本机草稿，请检查存储。" });
      return;
    }
    if (!session.user || !session.token || session.user.forumUserId !== this.draftOwner || server !== this.draftServer ||
        !draft || draft.intentId !== this.intentId || draft.submissionPending !== true) return;
    if (this.data.mode === "question" && !validFloor(draft.postNumber)) {
      this.setData({ message: "旧草稿缺少原楼层，请先核对原回复；草稿已保留。" });
      return;
    }
    const snapshot = JSON.stringify(draft);
    const mode = this.data.mode;
    const attempt = {};
    this.recoveryDialog = attempt;
    wx.showModal({
      title: "继续编辑待确认内容？",
      content: "原提交可能已生效，请先在我的发表中核对；再次提交可能重复。恢复后保留正文，不会自动提交。",
      confirmText: "继续编辑",
      success: (answer) => {
        if (this.recoveryDialog !== attempt) return;
        this.recoveryDialog = null;
        if (!answer.confirm || !this.previewVisible || origin() !== server || this.data.submitting ||
            this.data.mode !== mode || !this.submissionPending || this.intentId !== draft.intentId) return;
        try {
          const current = loadSession();
          if (!current.user || current.user.forumUserId !== session.user.forumUserId ||
              current.token !== session.token || current.generation !== session.generation ||
              JSON.stringify(readDraft(current, mode)) !== snapshot) return;
          const intent = newIntent(mode);
          saveSession(rememberDraft(current, mode, { ...draft, intentId: intent, submissionPending: false, submissionConflict: false }));
          this.intentId = intent;
          this.submissionPending = false;
          this.submissionConflict = false;
          this.conflictPersistenceFailed = false;
          this.setData({ submissionPending: false, submissionConflict: false, ok: false, message: "正文已保留，请核对后再提交。" });
        } catch (_) {
          this.setData({ message: "草稿未能保存，请检查本机存储后重试。" });
        }
      },
      fail: () => { if (this.recoveryDialog === attempt) this.recoveryDialog = null; }
    });
  },
  async submit() {
    if (this.data.submitting) return;
    if (!this.syncOwner()) return;
    if (this.submissionConflict) {
      this.setData({ message: this.conflictPersistenceFailed
        ? "提交标识存在冲突且本机记录未能保存，请不要关闭页面；恢复存储后先核对原发表。"
        : "提交标识对应了不同内容。请先在「我的」核对，再选择继续编辑。" });
      return;
    }
    if (this.data.ok && this.data.mode === "revise") {
      this.setData({ message: "修订已提交，请返回「我的」查看审核状态。" });
      return;
    }
    const session = loadSession();
    if (!session.user) {
      const next = encodeURIComponent(`/pages/composer/index?mode=${this.data.mode}&communityId=${this.data.communityId}&topicId=${this.data.topicId}&postNumber=${this.data.postNumber}`);
      wx.navigateTo({ url: `/pages/auth/index?next=${next}` });
      return;
    }
    if (!session.user.emailVerified) {
      this.setData({ ok: false, message: "验证邮箱后才能发表。" });
      return;
    }
    const owner = session.user.forumUserId;
    const generation = session.generation;
    const token = session.token;
    const server = origin();
    const epoch = this.composerEpoch;
    const stillCurrent = () => {
      const current = loadSession();
      return this.composerEpoch === epoch && origin() === server && current.token === token &&
        current.generation === generation && current.user && current.user.forumUserId === owner;
    };
    const stopIfChanged = () => {
      if (stillCurrent()) return false;
      if (this.composerEpoch === epoch) {
        if (this.syncOwner()) {
          this.setData({ submitting: false, ok: false, message: "登录状态已变化，请重新确认上次提交结果。" });
        }
      }
      return true;
    };
    const submissionKind = this.data.mode === "proof"
      ? "topic"
      : this.data.mode === "question" ? "reply" : "revision";
    const recoveringUnknown = Boolean(submissionKind && this.submissionPending);
    this.setData({ submitting: true, message: "" });
    if (this.data.mode === "proof" && !topicKinds.includes(this.data.topicKind)) {
      this.setData({ submitting: false, message: "草稿中的主题类型无法识别，请先选择有效类型。" });
      return;
    }
    if (this.data.mode === "proof" && this.data.topicKind && !recoveringUnknown) {
      const capability = await request("/api/v1/capabilities", { method: "GET" });
      if (stopIfChanged()) return;
      if (!capability.ok || !capability.body || capability.body.topicKind !== true) {
        this.setData({ submitting: false, message: "当前服务无法确认支持主题类型，草稿已保留；请检查服务后重试。" });
        return;
      }
    }
    if (submissionKind) {
      this.submissionPending = true;
      const next = rememberDraft(loadSession(), this.data.mode, {
        intentId: this.intentId,
        title: this.data.title,
        sourceMarkdown: this.data.sourceMarkdown,
        problemUid: this.data.problemUid,
        ...(this.data.mode === "proof" ? { topicKind: this.data.topicKind } : {}),
        communityId: this.data.communityId,
        topicId: this.data.topicId,
        postNumber: this.data.postNumber,
        expectedVersion: this.data.expectedVersion,
        excerpt: this.data.excerpt,
        submissionPending: true,
        submissionConflict: false
      });
      try {
        saveSession(next);
      } catch (_) {
        this.submissionPending = recoveringUnknown;
        this.setData({ submitting: false, submissionPending: recoveringUnknown, ok: false,
          message: "无法保存本机提交记录，本次未发送；请检查存储后重试。" });
        return;
      }
      this.setData({ submissionPending: true });
    }
    let result;
    if (recoveringUnknown) {
      const status = await request(
        `/api/v1/me/submissions/${submissionKind}/${encodeURIComponent(this.intentId)}`,
        { method: "GET" }
      );
      if (stopIfChanged()) return;
      if (!status.ok) {
        this.setData({
          submitting: false,
          ok: false,
          message: (status.error && status.error.message) || "暂时无法查询上次提交状态。请联网后重试。"
        });
        return;
      }
      if (status.body && status.body.found === true) {
        result = status;
      } else if (!status.body || status.body.found !== false) {
        this.setData({ submitting: false, ok: false, message: "提交状态无法识别，请稍后重试。" });
        return;
      }
    }
    if (!result && this.data.mode === "question" && !validFloor(this.data.postNumber)) {
      this.setData({ submitting: false, ok: false, message: "草稿缺少原楼层，请先核对原回复；草稿已保留。" });
      return;
    }
    if (!result && recoveringUnknown && this.data.mode === "proof" && this.data.topicKind) {
      const capability = await request("/api/v1/capabilities", { method: "GET" });
      if (stopIfChanged()) return;
      if (!capability.ok || !capability.body || capability.body.topicKind !== true) {
        this.setData({ submitting: false, message: "当前服务无法确认支持主题类型；待确认草稿已保留，请稍后重试。" });
        return;
      }
    }
    if (!result && this.data.mode === "question") {
      result = await request(`/api/v1/discussions/${this.data.topicId}/replies`, {
        method: "POST",
        json: questionBody({
          topicId: this.data.topicId,
          postNumber: this.data.postNumber,
          excerpt: this.data.excerpt,
          sourceMarkdown: this.data.sourceMarkdown,
          intentId: this.intentId
        })
      });
    } else if (!result && this.data.mode === "revise") {
      result = await request(`/api/v1/discussions/${this.data.topicId}/revisions`, {
        method: "POST",
        json: {
          sourceMarkdown: this.data.sourceMarkdown,
          expectedVersion: Number(this.data.expectedVersion),
          intentId: this.intentId
        }
      });
    } else if (!result) {
      result = await request("/api/v1/discussions", {
        method: "POST",
        json: proofBody({
          communityId: this.data.communityId,
          title: this.data.title,
          sourceMarkdown: this.data.sourceMarkdown,
          problemUid: this.data.problemUid || null,
          topicKind: this.data.topicKind,
          intentId: this.intentId
        })
      });
    }
    if (stopIfChanged()) return;
    if (!result.ok) {
      const revisionConflict = this.data.mode === "revise"
        && result.status === 409
        && result.error && result.error.code === "version_conflict";
      const requestConflict = result.status === 409 && !revisionConflict;
      const unknown = submissionKind && (result.status === 0 || result.status >= 500 || requestConflict);
      if (submissionKind) {
        this.submissionPending = Boolean(unknown);
        this.submissionConflict = requestConflict;
        const next = rememberDraft(loadSession(), this.data.mode, {
          intentId: this.intentId,
          title: this.data.title,
          sourceMarkdown: this.data.sourceMarkdown,
          problemUid: this.data.problemUid,
          ...(this.data.mode === "proof" ? { topicKind: this.data.topicKind } : {}),
          communityId: this.data.communityId,
          topicId: this.data.topicId,
          postNumber: this.data.postNumber,
          expectedVersion: this.data.expectedVersion,
          excerpt: this.data.excerpt,
          submissionPending: this.submissionPending,
          submissionConflict: this.submissionConflict
        });
        try {
          saveSession(next);
        } catch (_) {
          this.submissionPending = true;
          this.conflictPersistenceFailed = this.submissionConflict;
          this.setData({ submitting: false, submissionPending: true, submissionConflict: this.submissionConflict, ok: false,
            message: this.submissionConflict ? "提交标识存在冲突且本机记录未能保存，请不要关闭页面；恢复存储后先核对原发表。"
              : "本机提交状态未能保存，请检查存储后查询上次提交。" });
          return;
        }
      }
      const message = requestConflict
        ? "提交标识对应了不同内容。请先在「我的」核对，再选择继续编辑。"
        : revisionConflict
        ? "稿件版本已变化。请返回「我的发布」刷新后重新打开修订。"
        : (result.error && result.error.message) || "提交没有完成。可以再试一次。";
      this.setData({ ok: false, message });
      this.setData({ submitting: false, submissionPending: this.submissionPending, submissionConflict: this.submissionConflict });
      return;
    }
    if (this.data.mode !== "proof" && (!result.body ||
        !Number.isSafeInteger(result.body.topicId) ||
        result.body.topicId !== Number(this.data.topicId))) {
      this.setData({ submitting: false, ok: false, message: "提交回执的主题不一致，草稿已保留，请稍后核对。" });
      return;
    }
    if (this.data.mode === "proof" && this.data.topicKind &&
        (!result.body || result.body.topicKind !== this.data.topicKind)) {
      this.setData({ submitting: false, ok: false, message: "回执未确认所选主题类型，草稿已保留；请先在我的发表核对。" });
      return;
    }
    const cleared = rememberDraft(loadSession(), this.data.mode, {});
    try {
      saveSession(cleared);
    } catch (_) {
      this.submissionPending = true;
      this.setData({ submitting: false, submissionPending: true, ok: false,
        message: "已收到提交回执，但本机记录未能保存；请检查存储后查询上次提交。" });
      return;
    }
    this.submissionPending = false;
    this.submissionConflict = false;
    const state = result.body.state === "published" ? "已公开" : result.body.state === "pending" ? "待审" : result.body.state;
    const floor = result.body.postNumber ? `，楼层 ${result.body.postNumber}` : "";
    this.setData({
      ok: true,
      submitting: false,
      submissionPending: false,
      submissionConflict: false,
      message: `${state}。主题 ${result.body.topicId}${floor}。`
    });
  }
});
