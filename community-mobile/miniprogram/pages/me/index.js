const { appealBody, closureBody, logoutSession, expireSession, publicUserView, rememberDraft,
  beginAccountClosure, endAccountClosure } = require("../../utils/client");
const { loadSession, saveSession, request, origin } = require("../../utils/net");
const { isLocalDevtools, demoPort, localOrigin } = require("../../utils/dev_environment");
const { topicKindLabel } = require("../../utils/read_model");

function sameSession(a, b) {
  return a.token === b.token && a.generation === b.generation &&
    (a.user && a.user.forumUserId) === (b.user && b.user.forumUserId);
}

function ownerKey(server, session) {
  return session.user ? `${server}\u0000${session.user.forumUserId}` : null;
}

function revisionDraft(session) {
  const draft = session.drafts && session.drafts.revise;
  return draft && typeof draft === "object" && Object.keys(draft).length ? draft : null;
}

function topicStateLabel(topic) {
  if (topic.state === "published") {
    return topic.publiclyListed === true ? "已公开" : topic.publiclyListed === false ? "未公开" : "公开状态待核对";
  }
  return { pending: "待审", needs_revision: "退回待修订", draft: "草稿", withdrawn: "已撤下" }[topic.state] || "状态未知";
}

function appealStateLabel(state) {
  switch (state) {
    case 'none': return '未提交';
    case 'open': return '待复核';
    case 'upheld': return '已维持原决定';
    case 'reversed': return '已撤销原决定';
    case 'adjusted': return '已调整扣分';
    default: return '状态待核对';
  }
}

function reportKeys(server, owner) {
  if (typeof wx.getStorageInfoSync !== "function") throw new Error("storage enumeration unavailable");
  const prefixes = ["pending", "draft"].map((kind) =>
    `community.report.${kind}.${encodeURIComponent(server)}.${encodeURIComponent(owner)}.`);
  return wx.getStorageInfoSync().keys.filter((key) => typeof key === "string" && prefixes.some((prefix) =>
    key.startsWith(prefix) && /^[1-9]\d*\.[1-9]\d*$/.test(key.slice(prefix.length))));
}

function snapshotReports(server, owner) {
  const records = new Map();
  let failed = false;
  for (const key of reportKeys(server, owner)) {
    try { records.set(key, JSON.stringify(wx.getStorageSync(key))); }
    catch (_) { failed = true; }
  }
  return { records, failed };
}

function emptyPrivate() {
  return {
    signedIn: false, handle: "", emailVerified: false, topics: [], replies: [],
    entries: [], notifications: [], trust: "", netPoints: "", nickname: "",
    bio: "", researchAreas: "", campusBadgeVisible: false, campusEligible: false,
    decisionId: "", reason: "", appealSending: false, appealMessage: "", blockHandle: "", closureEmail: "",
    closurePassword: "", confirmation: "", publicView: "", message: "", hasSuspendedDrafts: false, hasLegacyDrafts: false,
    postsState: "loading", reputationState: "loading", notificationsState: "loading", profileState: "loading", openingNotice: "", noticeTargetMessage: "",
    hasRevisionDraft: false, revisionDraftPending: false,
    feedItems: [], blockedUsers: [], feedState: "loading", blocksState: "loading", changingBlock: false,
    myReports: [], reportsState: "loading"
  };
}

Page({
  data: {
    signedIn: false,
    handle: "",
    emailVerified: false,
    topics: [],
    replies: [],
    entries: [],
    notifications: [],
    trust: "",
    netPoints: "",
    nickname: "",
    bio: "",
    researchAreas: "",
    campusBadgeVisible: false,
    campusEligible: false,
    decisionId: "",
    reason: "",
    appealSending: false,
    appealMessage: "",
    blockHandle: "",
    closureEmail: "",
    closurePassword: "",
    confirmation: "",
    message: "",
    publicView: "",
    hasSuspendedDrafts: false,
    hasLegacyDrafts: false,
    hasRevisionDraft: false,
    revisionDraftPending: false,
    feedItems: [], blockedUsers: [], feedState: "loading", blocksState: "loading", changingBlock: false,
    myReports: [], reportsState: "loading",
    postsState: "loading",
    reputationState: "loading",
    notificationsState: "loading",
    profileState: "loading",
    openingNotice: "",
    noticeTargetMessage: "",
    devToolsVisible: false, devPort: '8000', devStatus: ''
  },
  onShow() {
    this.noticeVisible = true;
    const visible = isLocalDevtools();
    const match = /^http:\/\/127\.0\.0\.1:(\d{1,5})$/.exec(origin());
    this.setData({ devToolsVisible: visible, devPort: match ? match[1] : '8000', devStatus: '' });
    this.refresh();
    this.refreshSafety();
    this.refreshReports();
  },
  editDemoPort(event) {
    if (!isLocalDevtools()) return;
    this.setData({ devPort: String(event.detail.value), devStatus: '' });
  },
  changeDemoPort() {
    if (!isLocalDevtools() || !this.noticeVisible) return;
    const input = this.data.devPort;
    const port = demoPort(input);
    if (!port) { this.setData({ devStatus: '请输入 1 到 65535 的本机端口。' }); return; }
    const previous = origin();
    const target = localOrigin(port);
    if (previous === target) { this.setData({ devStatus: '当前已连接此本机地址。' }); return; }
    wx.showModal({
      title: '切换本机演示服务？',
      content: '切换后需重新登录；原服务草稿保留在本机，未保存的资料会清空。',
      confirmText: '确认切换',
      success: (answer) => {
        if (!answer.confirm || !this.noticeVisible || !isLocalDevtools() || origin() !== previous || this.data.devPort !== input) return;
        const app = getApp();
        if (!app || !app.globalData) { this.setData({ devStatus: '无法读取本机配置，服务没有切换。' }); return; }
        try {
          wx.setStorageSync('community.devPort', String(port));
        } catch (_) {
          this.setData({ devStatus: '无法保存本机端口，服务没有切换。' });
          return;
        }
        app.globalData.apiBase = target;
        this.refreshEpoch = (this.refreshEpoch || 0) + 1;
        this.noticeEpoch = (this.noticeEpoch || 0) + 1;
        this.noticeInFlight = null;
        this.displayOwner = null;
        this.profileEdits = {};
        this.setData({ ...emptyPrivate(), devPort: String(port), devStatus: `已切换至 ${target}，请重新登录。` });
        this.refresh().catch(() => {
          if (this.noticeVisible && isLocalDevtools() && origin() === target) {
            this.setData({ devStatus: '已切换服务，但账号记录读取失败，请检查本机存储。' });
          }
        });
      }
    });
  },
  onHide() {
    this.noticeVisible = false;
    this.reportsEpoch = (this.reportsEpoch || 0) + 1;
    this.safetyEpoch = (this.safetyEpoch || 0) + 1;
    this.safetyOperation = (this.safetyOperation || 0) + 1;
    this.revisionDialog = null;
    this.noticeEpoch = (this.noticeEpoch || 0) + 1;
    this.noticeInFlight = null;
    this.setData({ openingNotice: "", changingBlock: false });
  },
  onUnload() {
    this.noticeVisible = false;
    this.reportsEpoch = (this.reportsEpoch || 0) + 1;
    this.safetyEpoch = (this.safetyEpoch || 0) + 1;
    this.safetyOperation = (this.safetyOperation || 0) + 1;
    this.revisionDialog = null;
    this.noticeEpoch = (this.noticeEpoch || 0) + 1;
    this.noticeInFlight = null;
  },
  async refresh() {
    const session = loadSession();
    const server = origin();
    const epoch = this.refreshEpoch = (this.refreshEpoch || 0) + 1;
    const owner = session.token ? ownerKey(server, session) : null;
    if (this.displayOwner !== owner) {
      this.displayOwner = owner;
      this.profileEdits = {};
      this.profileEditRevision = 0;
      this.setData(emptyPrivate());
    }
    if (!session.user || !session.token) {
      this.setData({ ...emptyPrivate(), hasSuspendedDrafts: Boolean(session.suspendedDrafts && session.suspendedDrafts.length) });
      return;
    }
    this.setData({ signedIn: true, handle: session.user.handle,
      emailVerified: Boolean(session.user.emailVerified), postsState: "loading", reputationState: "loading",
      notificationsState: "loading", profileState: "loading" });
    const current = () => this.refreshEpoch === epoch && sameSession(session, loadSession()) && origin() === server;
    const noticeRevision = this.noticeReadRevision || 0;
    const accept = (result) => {
      if (!current()) return false;
      if (result.status !== 401) return true;
      this.expirePrivateSession({ session, server });
      return false;
    };
    this.setData({
      hasSuspendedDrafts: Boolean(session.suspendedDrafts && session.suspendedDrafts.length),
      hasLegacyDrafts: Boolean(session.suspendedDrafts && session.suspendedDrafts.some((item) =>
        item && item.owner === session.user.forumUserId && item.server === null)),
      hasRevisionDraft: Boolean(revisionDraft(session)),
      revisionDraftPending: Boolean(revisionDraft(session) && (revisionDraft(session).submissionPending || revisionDraft(session).submissionConflict))
    });
    let self = null;
    let visible = null;
    const applyProfile = () => {
      if (!current() || !self) return;
      this.setData({
        ...(!(this.profileEdits || {}).nickname ? { nickname: self.nickname || (visible ? visible.nickname : "") } : {}),
        ...(!(this.profileEdits || {}).bio ? { bio: self.bio || "" } : {}),
        ...(!(this.profileEdits || {}).researchAreas ? { researchAreas: (self.researchAreas || []).join("、") } : {}),
        ...(!(this.profileEdits || {}).campusBadgeVisible ? { campusBadgeVisible: Boolean(self.campusBadgeVisible) } : {}),
        campusEligible: Boolean(self.campusEligible)
      });
    };
    await Promise.all([
      request("/api/v1/me/posts").then((posts) => {
        if (!accept(posts)) return;
        const valid = posts.ok && posts.body && Array.isArray(posts.body.topics) &&
          posts.body.topics.every((item) => item && typeof item === "object") &&
          (posts.body.replies === undefined || (Array.isArray(posts.body.replies) &&
            posts.body.replies.every((item) => item && typeof item === "object")));
        this.setData({
          topics: valid ? posts.body.topics.map((item) => ({ ...item, stateLabel: topicStateLabel(item), topicKindLabel: topicKindLabel(item.topicKind) })) : [],
          replies: valid ? (posts.body.replies || []).map((item) => ({
            ...item, preview: String(item.sourceMarkdown || "").replace(/\s+/g, " ").slice(0, 120)
          })) : [],
          postsState: valid ? "ready" : "error",
          message: valid ? "" : ((posts.error && posts.error.message) || "账号信息暂时不能读取。")
        });
      }),
      request("/api/v1/me/reputation").then((reputation) => {
        if (!accept(reputation)) return;
        this.setData({ entries: reputation.ok ? (reputation.body.entries || []).map((entry) =>
          ({ ...entry, appealStateLabel: appealStateLabel(entry.appealState) })) : [],
          trust: reputation.ok ? reputation.body.publicTrustLevel : "",
          netPoints: reputation.ok ? String(reputation.body.netPoints) : "",
          reputationState: reputation.ok ? "ready" : "error" });
      }),
      request("/api/v1/me/notifications").then((notifications) => {
        if (!accept(notifications)) return;
        if (noticeRevision !== (this.noticeReadRevision || 0)) return;
        this.setData({ notifications: notifications.ok ? notifications.body.items || [] : [],
          notificationsState: notifications.ok ? "ready" : "error" });
      }),
      request("/api/v1/me").then((me) => {
        if (!accept(me)) return;
        self = me.ok ? me.body : null;
        this.setData({ profileState: me.ok ? "ready" : "error" });
        applyProfile();
      }),
      request(`/api/v1/users/${session.user.handle}`).then((profile) => {
        if (!current()) return;
        visible = profile.ok ? publicUserView(profile.body) : null;
        this.setData({ publicView: visible ? `${visible.nickname} · ${visible.publicTrustLevel}` : "暂时无法读取" });
        applyProfile();
      })
    ]);
  },
  login() {
    wx.navigateTo({ url: "/pages/auth/index" });
  },
  openPublicProfile() {
    const context = this.privateContext();
    const handle = context && context.session.user && context.session.user.handle;
    if (typeof handle !== "string" || !/^[a-z0-9-]{3,32}$/.test(handle)) return;
    wx.navigateTo({ url: `/pages/user/index?handle=${encodeURIComponent(handle)}` });
  },
  privateContext() {
    const session = loadSession();
    const server = origin();
    if (session.user && session.token && this.displayOwner === ownerKey(server, session)) return { session, server };
    this.refreshEpoch = (this.refreshEpoch || 0) + 1;
    this.displayOwner = null;
    this.setData({ ...emptyPrivate(),
      hasSuspendedDrafts: Boolean(session.suspendedDrafts && session.suspendedDrafts.length),
      message: "账号或服务已变化，请重新进入我的页面。" });
    return null;
  },
  privateCurrent(context) {
    return origin() === context.server && sameSession(context.session, loadSession()) &&
      this.displayOwner === ownerKey(context.server, context.session);
  },
  expirePrivateSession(context) {
    if (!this.privateCurrent(context)) return;
    let expired;
    try {
      expired = expireSession(loadSession(), context.server);
      saveSession(expired);
    } catch (_) {
      this.refreshEpoch = (this.refreshEpoch || 0) + 1;
      this.displayOwner = null;
      this.setData({ ...emptyPrivate(), message: "登录已失效，但本机草稿状态未能保存，请检查存储。" });
      return;
    }
    this.refreshEpoch = (this.refreshEpoch || 0) + 1;
    this.displayOwner = null;
    this.setData({ ...emptyPrivate(), hasSuspendedDrafts: Boolean(expired.suspendedDrafts && expired.suspendedDrafts.length),
      message: expired.suspendedDrafts && expired.suspendedDrafts.length
        ? "登录已失效，请重新登录。原账号草稿暂时保留在本机。"
        : "登录已失效，请重新登录。" });
  },
  restoreLegacyDrafts() {
    const session = loadSession();
    const server = origin();
    const owner = session.user && session.user.forumUserId;
    const records = session.suspendedDrafts || [];
    const legacy = records.find((item) => item && item.owner === owner && item.server === null);
    if (!owner || !legacy) return;
    const original = JSON.stringify(legacy);
    wx.showModal({
      title: "恢复旧版草稿？",
      content: "旧版未记录服务地址。请确认当前账号和服务就是草稿原来的归属，再恢复。",
      success: (answer) => {
        if (!answer.confirm) return;
        const current = loadSession();
        if (!sameSession(session, current) || origin() !== server) return;
        const items = current.suspendedDrafts || [];
        const match = items.find((item) => item && item.owner === owner && item.server === null && JSON.stringify(item) === original);
        if (!match) return;
        const drafts = current.drafts || {};
        if (Object.keys(match.drafts || {}).some((key) => {
          if (!Object.prototype.hasOwnProperty.call(drafts, key)) return false;
          const currentDraft = drafts[key];
          return !currentDraft || typeof currentDraft !== "object" || Object.keys(currentDraft).length > 0;
        })) {
          this.setData({ message: "当前已有同类草稿，请先处理当前草稿，再恢复旧版草稿。" });
          return;
        }
        const remaining = items.filter((item) => item !== match);
        const next = { ...current, drafts: { ...drafts, ...match.drafts } };
        if (remaining.length) next.suspendedDrafts = remaining;
        else delete next.suspendedDrafts;
        saveSession(next);
        this.setData({ hasLegacyDrafts: false, hasSuspendedDrafts: Boolean(remaining.length), message: "旧版草稿已恢复。" });
      }
    });
  },
  discardSuspendedDrafts() {
    const session = loadSession();
    if (!session.suspendedDrafts || !session.suspendedDrafts.length) return;
    const original = JSON.stringify(session.suspendedDrafts);
    wx.showModal({
      title: "清除本机草稿？",
      content: "清除后无法恢复这些未发表的草稿。",
      success: (answer) => {
        if (!answer.confirm) return;
        const current = loadSession();
        if (!sameSession(session, current) || JSON.stringify(current.suspendedDrafts) !== original) return;
        const next = { ...current };
        delete next.suspendedDrafts;
        saveSession(next);
        this.setData({ hasSuspendedDrafts: false, message: "本机待恢复草稿已清除。" });
      }
    });
  },
  async logout() {
    const context = this.privateContext();
    if (!context) return;
    const { session, server } = context;
    const result = await request("/api/v1/auth/logout", { method: "POST" });
    if (!sameSession(session, loadSession()) || origin() !== server) return;
    if (!result.ok || !result.body || result.body.ok !== true) {
      this.setData({ message: "退出结果未确认，请检查网络后重试。" });
      return;
    }
    const next = expireSession(loadSession(), server);
    try {
      saveSession(next);
    } catch (_) {
      this.setData({ message: "服务器已退出，但本机草稿状态未能保存，请检查存储后重试。" });
      return;
    }
    this.refreshEpoch = (this.refreshEpoch || 0) + 1;
    this.displayOwner = null;
    this.setData({ ...emptyPrivate(), hasSuspendedDrafts: Boolean(next.suspendedDrafts && next.suspendedDrafts.length),
      message: next.suspendedDrafts && next.suspendedDrafts.length
        ? "已退出这一台设备，社区账号还在。待恢复草稿保留在本机。"
        : "已退出这一台设备，社区账号还在。" });
  },
  editBlock(event) {
    this.setData({ blockHandle: event.detail.value });
  },
  editClosureEmail(event) {
    this.setData({ closureEmail: event.detail.value });
  },
  editClosurePassword(event) {
    this.setData({ closurePassword: event.detail.value });
  },
  editConfirmation(event) {
    this.setData({ confirmation: event.detail.value });
  },
  async refreshSafety() {
    if (this.noticeVisible === false || !this.data.signedIn) return;
    let context;
    try { context = this.privateContext(); } catch (_) {
      this.setData({ feedItems: [], blockedUsers: [], feedState: "error", blocksState: "error" }); return;
    }
    if (!context) return;
    const epoch = this.safetyEpoch = (this.safetyEpoch || 0) + 1;
    this.setData({ feedState: "loading", blocksState: "loading", feedItems: [], blockedUsers: [] });
    const current = () => {
      if (this.noticeVisible === false || this.safetyEpoch !== epoch) return false;
      try { return this.privateCurrent(context); } catch (_) {
        this.setData({ feedItems: [], blockedUsers: [], feedState: "error", blocksState: "error" }); return false;
      }
    };
    const load = async (path, kind) => {
      let result;
      try { result = await request(path); } catch (_) {
        if (current()) this.setData(kind === "feed" ? { feedItems: [], feedState: "error" }
          : { blockedUsers: [], blocksState: "error" });
        return;
      }
      if (!current()) return;
      if (result.status === 401) { this.expirePrivateSession(context); return; }
      const items = result.body && result.body.items;
      const valid = result.ok && Array.isArray(items) && items.every((item) => item &&
        (kind === "feed" ? Number.isSafeInteger(item.id) && item.id > 0 && typeof item.title === "string"
          : typeof item.handle === "string" && /^[a-z0-9-]{3,32}$/.test(item.handle) && typeof item.nickname === "string"));
      this.setData(kind === "feed"
        ? { feedItems: valid ? items : [], feedState: valid ? "ready" : "error" }
        : { blockedUsers: valid ? items : [], blocksState: valid ? "ready" : "error" });
    };
    await Promise.all([load("/api/v1/me/feed", "feed"), load("/api/v1/me/blocks", "blocks")]);
  },
  async refreshReports() {
    if (this.noticeVisible === false || !this.data.signedIn) return;
    let context;
    try { context = this.privateContext(); } catch (_) {
      this.setData({ myReports: [], reportsState: "error" }); return;
    }
    if (!context) return;
    const epoch = this.reportsEpoch = (this.reportsEpoch || 0) + 1;
    this.setData({ myReports: [], reportsState: "loading" });
    try {
      const result = await request("/api/v1/me/reports");
      if (this.noticeVisible === false || this.reportsEpoch !== epoch || !this.privateCurrent(context)) return;
      if (result.status === 401) { this.expirePrivateSession(context); return; }
      const items = result.body && result.body.items;
      const valid = result.ok && Array.isArray(items) && items.every((item) => item &&
        typeof item.reportId === "string" && /^rep-[a-z0-9-]{1,80}$/.test(item.reportId) &&
        Number.isSafeInteger(item.topicId) && item.topicId > 0 && Number.isSafeInteger(item.postNumber) && item.postNumber > 0 &&
        ["processing", "processed", "unknown"].includes(item.status));
      this.setData({ myReports: valid ? items.map((item) => ({ reportId: item.reportId, topicId: item.topicId,
        postNumber: item.postNumber, status: item.status,
        statusLabel: item.status === "processing" ? "处理中" : item.status === "processed" ? "已处理" : "状态待核对" })) : [],
        reportsState: valid ? "ready" : "error" });
    } catch (_) {
      if (this.noticeVisible !== false && this.reportsEpoch === epoch) this.setData({ myReports: [], reportsState: "error" });
    }
  },
  openReport(event) {
    if (this.noticeVisible === false || !this.privateContext() || this.data.reportsState !== "ready") return;
    const item = this.data.myReports.find((report) => report.reportId === event.currentTarget.dataset.id);
    if (!item) return;
    wx.navigateTo({ url: `/pages/discussion/detail?topicId=${item.topicId}&postNumber=${item.postNumber}` });
  },
  openFeedTopic(event) {
    if (this.noticeVisible === false || !this.privateContext() || this.data.feedState !== "ready") return;
    const id = Number(event.currentTarget.dataset.id);
    if (!Number.isSafeInteger(id) || id < 1 || !this.data.feedItems.some((item) => item.id === id)) return;
    wx.navigateTo({ url: `/pages/discussion/detail?topicId=${id}&postNumber=1` });
  },
  async blockUser() {
    return this.changeBlock(this.data.blockHandle.trim(), true);
  },
  async unblockUser() {
    return this.changeBlock(this.data.blockHandle.trim(), false);
  },
  async unblockListed(event) {
    const handle = event.currentTarget.dataset.handle;
    if (this.data.blocksState !== "ready" || !this.data.blockedUsers.some((item) => item.handle === handle)) return;
    return this.changeBlock(handle, false);
  },
  async changeBlock(handle, enabled) {
    if (this.noticeVisible === false || this.data.changingBlock) return;
    let context;
    try { context = this.privateContext(); } catch (_) {
      this.setData({ feedItems: [], blockedUsers: [], feedState: "error", blocksState: "error",
        message: "无法读取本机登录状态，请检查存储。" }); return;
    }
    if (!context) return;
    if (!/^[a-z0-9-]{3,32}$/.test(handle)) { this.setData({ message: "请填写有效用户名。" }); return; }
    const operation = this.safetyOperation = (this.safetyOperation || 0) + 1;
    this.safetyEpoch = (this.safetyEpoch || 0) + 1;
    this.setData({ changingBlock: true, feedItems: [], blockedUsers: [], feedState: "loading", blocksState: "loading" });
    const current = () => {
      if (this.noticeVisible === false || this.safetyOperation !== operation) return false;
      try { return this.privateCurrent(context); } catch (_) {
        this.setData({ changingBlock: false, feedItems: [], blockedUsers: [], feedState: "error", blocksState: "error",
          message: "无法读取本机登录状态，请检查存储后核对名单。" }); return false;
      }
    };
    try {
      const result = await request(`/api/v1/me/blocks/${encodeURIComponent(handle)}`, { method: enabled ? "PUT" : "DELETE" });
      if (this.safetyOperation !== operation) {
        let same = false;
        try { same = this.noticeVisible !== false && this.privateCurrent(context); } catch (_) { /* retry after storage recovers */ }
        if (same && !this.data.changingBlock) await this.refreshSafety();
        return;
      }
      if (!current()) return;
      if (result.status === 401) { this.expirePrivateSession(context); return; }
      const confirmed = result.ok && result.body && result.body.handle === handle && result.body.blocked === enabled;
      this.setData({ message: confirmed ? (enabled ? `已屏蔽 ${handle}。公开讨论仍可阅读。` : `已解除屏蔽 ${handle}。`)
        : "操作结果未确认，请核对屏蔽名单后重试。" });
      await this.refreshSafety();
    } catch (_) {
      if (current()) {
        this.setData({ message: "操作结果未确认，请检查连接并核对屏蔽名单。" });
        await this.refreshSafety();
      }
    } finally {
      if (current()) {
        this.setData({ changingBlock: false });
      }
    }
  },
  async closeAccount() {
    let context;
    try { context = this.privateContext(); } catch (_) {
      this.setData({ message: "无法读取本机登录状态，请检查存储后再操作。" });
      return;
    }
    if (!context) return;
    const { session, server } = context;
    const owner = session.user.forumUserId;
    if (!beginAccountClosure(server, owner)) return;
    let captured = null;
    let confirmed = false;
    try { captured = snapshotReports(server, owner); } catch (_) { /* Continue the server request; report cleanup failure later. */ }
    try {
      const result = await request("/api/v1/account/closure", {
        method: "POST",
        json: closureBody({
          email: this.data.closureEmail.trim(),
          password: this.data.closurePassword,
          confirmation: this.data.confirmation.trim(),
          intentId: `mp-close-${session.user ? session.user.forumUserId : "guest"}`
        })
      });
      if (!result.ok || !result.body || typeof result.body.closureId !== "string" || !result.body.closureId.trim()) {
        if (!this.privateCurrent(context)) return;
        const unknown = result.ok || !result.status || result.status >= 500 || result.status === 409;
        this.setData({ message: unknown ? "注销结果尚未确认，请检查账号状态后再操作。" : (result.error && result.error.message) || "没有注销。" });
        return;
      }
      confirmed = true;
      let cleanupFailed = captured === null || captured.failed;
      try {
        for (const key of reportKeys(server, owner)) {
          try {
            if (captured && captured.records.has(key) && JSON.stringify(wx.getStorageSync(key)) === captured.records.get(key)) {
              wx.removeStorageSync(key);
            } else cleanupFailed = true;
          } catch (_) { cleanupFailed = true; }
        }
      } catch (_) { cleanupFailed = true; }
      let currentSession;
      try { currentSession = loadSession(); } catch (_) {
        this.setData({ message: "账号已注销，但本机资料未能读取或清除，请检查本机存储。" });
        return;
      }
      if (!sameSession(session, currentSession) || origin() !== server) {
        const currentOwner = currentSession.user && currentSession.user.forumUserId;
        if (String(currentOwner) !== String(owner) || origin() !== server) {
          const suspended = currentSession.suspendedDrafts;
          if (Array.isArray(suspended)) {
            const remaining = suspended.filter((item) =>
              !item || String(item.owner) !== String(owner) || item.server !== server);
            if (remaining.length !== suspended.length) {
              const next = { ...currentSession };
              if (remaining.length) next.suspendedDrafts = remaining;
              else delete next.suspendedDrafts;
              try { saveSession(next); } catch (_) { cleanupFailed = true; }
            }
          }
        }
        if (cleanupFailed) this.setData({ message: "此前已注销账号的本机资料未能全部清除，请检查存储。" });
        return;
      }
      const next = logoutSession(currentSession);
      if (Array.isArray(next.suspendedDrafts)) {
        next.suspendedDrafts = next.suspendedDrafts.filter((item) =>
          !item || String(item.owner) !== String(owner) || item.server !== server);
        if (!next.suspendedDrafts.length) delete next.suspendedDrafts;
      }
      try { saveSession(next); } catch (_) {
        this.setData({ message: "账号已注销，本机登录状态未能清除，请检查本机存储。" });
        return;
      }
      this.refreshEpoch = (this.refreshEpoch || 0) + 1;
      this.displayOwner = null;
      this.setData({
        ...emptyPrivate(),
        hasSuspendedDrafts: Boolean(next.suspendedDrafts && next.suspendedDrafts.length),
        message: `注销回执 ${result.body.closureId}。网页、小程序和 App 的登录都已失效。${cleanupFailed ? "本机举报记录未能全部清除，请检查存储。" : ""}`
      });
    } catch (_) {
      this.setData({ message: confirmed
        ? "账号已注销，但本机资料未能读取或清除，请检查本机存储。"
        : "注销结果尚未确认，本机记录已保留。请检查账号状态后再操作。" });
    } finally { endAccountClosure(server, owner, confirmed); }
  },
  compose() {
    wx.navigateTo({ url: "/pages/composer/index?mode=proof&communityId=number-theory&problemUid=Q-A" });
  },
  openCorrections() {
    try {
      const session = loadSession();
      if (!this.noticeVisible || !session.token || !session.user) return;
      wx.navigateTo({ url: '/pages/correction/index' });
    } catch (_) { this.setData({ message: '无法读取登录状态，请检查本机存储。' }); }
  },
  submitNews() {
    wx.navigateTo({ url: "/pages/news/submit" });
  },
  revise(event) {
    let context;
    try { context = this.privateContext(); } catch (_) {
      this.setData({ message: "无法读取本机修订草稿，请检查存储。" }); return;
    }
    if (!context) return;
    const topic = event.currentTarget.dataset;
    const topicId = Number(topic.id);
    const returned = this.data.topics.find((item) => Number(item.topicId) === topicId);
    if (!returned || returned.state !== "needs_revision") {
      this.setData({ message: "这份退回稿已不在本人发布列表中，请刷新后重试。" });
      return;
    }
    const sourceMarkdown = returned.sourceMarkdown;
    const expectedVersion = Number(returned.version);
    if (typeof sourceMarkdown !== "string" || !Number.isInteger(expectedVersion) || expectedVersion < 1) {
      this.setData({ message: "这份退回稿的正文或版本暂时无法读取，请刷新本人发布列表后重试。" });
      return;
    }
    const draft = revisionDraft(context.session);
    if (draft) {
      if (Number(draft.topicId) !== topicId) {
        this.setData({ hasRevisionDraft: true, revisionDraftPending: Boolean(draft.submissionPending || draft.submissionConflict),
          message: "已有另一份修订草稿，请先继续处理或放弃该草稿。" });
        return;
      }
      this.resumeRevision();
      return;
    }
    try {
      saveSession(rememberDraft(context.session, "revise", { topicId, expectedVersion, sourceMarkdown, submissionPending: false }));
    } catch (_) {
      this.setData({ message: "本机修订草稿无法保存，请检查存储后重试。" }); return;
    }
    wx.navigateTo({
      url: `/pages/composer/index?mode=revise&topicId=${topicId}&expectedVersion=${expectedVersion}`
    });
  },
  resumeRevision() {
    let context;
    try { context = this.privateContext(); } catch (_) {
      this.setData({ message: "无法读取本机修订草稿，请检查存储。" }); return;
    }
    if (!context) return;
    const draft = revisionDraft(context.session);
    const topicId = Number(draft && draft.topicId);
    const expectedVersion = Number(draft && draft.expectedVersion);
    if (!Number.isSafeInteger(topicId) || topicId < 1 || !Number.isSafeInteger(expectedVersion) || expectedVersion < 1) {
      this.setData({ message: "本机修订草稿缺少主题或版本，请先核对，草稿已保留。" }); return;
    }
    wx.navigateTo({ url: `/pages/composer/index?mode=revise&topicId=${topicId}&expectedVersion=${expectedVersion}` });
  },
  discardRevision() {
    if (this.revisionDialog || this.noticeVisible === false) return;
    let context;
    try { context = this.privateContext(); } catch (_) {
      this.setData({ message: "无法读取本机修订草稿，请检查存储。" }); return;
    }
    if (!context) return;
    const draft = revisionDraft(context.session);
    if (!draft) return;
    if (draft.submissionPending || draft.submissionConflict) {
      this.setData({ message: "修订结果尚未确认，请先继续草稿并核对提交结果。" }); return;
    }
    const snapshot = JSON.stringify(draft);
    const attempt = {};
    this.revisionDialog = attempt;
    wx.showModal({
      title: "放弃本机修订草稿？", content: "放弃后，本机未提交的修订内容无法恢复。", confirmText: "放弃草稿",
      success: (answer) => {
        if (this.revisionDialog !== attempt) return;
        this.revisionDialog = null;
        if (!answer.confirm || this.noticeVisible === false) return;
        try {
          if (!this.privateCurrent(context)) return;
          const current = loadSession();
          if (JSON.stringify(revisionDraft(current)) !== snapshot) return;
          saveSession(rememberDraft(current, "revise", {}));
          this.setData({ hasRevisionDraft: false, revisionDraftPending: false, message: "已放弃本机修订草稿。" });
        } catch (_) {
          this.setData({ message: "本机修订草稿未能清除，请检查存储后重试。" });
        }
      },
      fail: () => { if (this.revisionDialog === attempt) this.revisionDialog = null; }
    });
  },
  markProfileEdited(field) {
    this.profileEditRevision = (this.profileEditRevision || 0) + 1;
    this.profileEdits = { ...this.profileEdits, [field]: this.profileEditRevision };
  },
  editNickname(event) {
    this.markProfileEdited("nickname");
    this.setData({ nickname: event.detail.value });
  },
  editBio(event) {
    this.markProfileEdited("bio");
    this.setData({ bio: event.detail.value });
  },
  editAreas(event) {
    this.markProfileEdited("researchAreas");
    this.setData({ researchAreas: event.detail.value });
  },
  toggleBadge(event) {
    this.markProfileEdited("campusBadgeVisible");
    this.setData({ campusBadgeVisible: Boolean(event.detail.value.length) });
  },
  async saveProfile() {
    const context = this.privateContext();
    if (!context) return;
    const submittedEdits = { ...this.profileEdits };
    const areas = this.data.researchAreas.split(/[、,，]/).map((item) => item.trim()).filter(Boolean);
    const result = await request("/api/v1/me", {
      method: "PUT",
      json: {
        nickname: this.data.nickname.trim(),
        bio: this.data.bio,
        researchAreas: areas,
        campusBadgeVisible: this.data.campusBadgeVisible
      }
    });
    if (!this.privateCurrent(context)) return;
    this.setData({
      message: result.ok ? "公开资料已更新。" : ((result.error && result.error.message) || "资料没有保存。")
    });
    if (result.ok) {
      for (const field of Object.keys(submittedEdits)) {
        if (this.profileEdits && this.profileEdits[field] === submittedEdits[field]) delete this.profileEdits[field];
      }
      this.refresh();
    }
  },
  async openNotice(event) {
    const context = this.privateContext();
    if (!context) return;
    if (this.noticeVisible === false || this.data.notificationsState !== "ready") return;
    const id = event.currentTarget.dataset.id;
    const notice = (this.data.notifications || []).find((item) => item && item.id === id);
    if (typeof id !== "string" || !/^[A-Za-z0-9_-]{1,80}$/.test(id) || !notice) return;
    if (this.noticeInFlight && this.privateCurrent(this.noticeInFlight.context)) return;
    const operation = { context, epoch: this.noticeEpoch || 0, sequence: this.noticeSequence = (this.noticeSequence || 0) + 1 };
    this.noticeInFlight = operation;
    const current = () => this.noticeVisible !== false && (this.noticeEpoch || 0) === operation.epoch &&
      this.noticeInFlight === operation && this.privateCurrent(context);
    this.setData({ openingNotice: id, message: "", noticeTargetMessage: "" });
    try {
      const result = await request(`/api/v1/me/notifications/${encodeURIComponent(id)}/read?includeTargetType=true`, { method: "POST" });
      if (!current()) return;
      if (result.status === 401) {
        this.expirePrivateSession(context);
        return;
      }
      if (!result.ok || !result.body || result.body.id !== id || result.body.read !== true) {
        this.setData({ message: "通知已读状态尚未确认，请检查网络后重试。" });
        return;
      }
      this.noticeReadRevision = (this.noticeReadRevision || 0) + 1;
      this.setData({ notificationsState: "ready", notifications: (this.data.notifications || []).map((item) =>
        item && item.id === id ? { ...item, read: true } : item) });
      if (result.body.targetType === 'correction_review') {
        wx.navigateTo({ url: '/pages/correction/index?history=1',
          fail: () => { if (this.noticeVisible !== false && (this.noticeEpoch || 0) === operation.epoch &&
            this.noticeSequence === operation.sequence && this.privateCurrent(context)) {
            this.setData({ message: '通知已读，但暂时无法打开更正记录，请重试。' });
          } } });
        return;
      }
      if (result.body.targetType === 'submission_review' || result.body.targetType === 'reply_review') {
        const replyReview = result.body.targetType === 'reply_review';
        this.refresh().catch(() => {
          if (this.noticeVisible !== false && (this.noticeEpoch || 0) === operation.epoch &&
              this.noticeSequence === operation.sequence && this.privateCurrent(context)) {
            this.setData({ postsState: 'error' });
          }
        });
        const failed = () => {
          if (this.noticeVisible !== false && (this.noticeEpoch || 0) === operation.epoch &&
              this.noticeSequence === operation.sequence && this.privateCurrent(context)) {
            this.setData({ noticeTargetMessage: `通知已读，请在“${replyReview ? '我的回复' : '我的发表'}”查看审核结果。` });
          }
        };
        if (typeof wx.pageScrollTo === 'function') wx.pageScrollTo({ selector: replyReview ? '#my-replies' : '#my-publications', duration: 300, fail: failed });
        else failed();
        return;
      }
      if (result.body.targetType !== undefined && result.body.targetType !== 'other') {
        this.setData({ message: '通知已读，但目标暂时无法识别。' });
        return;
      }
      if (notice.topicId == null && notice.postNumber == null) {
        this.setData({ message: "通知已读。" });
        return;
      }
      const topicId = Number(notice.topicId);
      const postNumber = Number(notice.postNumber);
      if (!Number.isSafeInteger(topicId) || topicId <= 0 || !Number.isSafeInteger(postNumber) || postNumber <= 0) {
        this.setData({ message: "通知已读，但目标楼层无法识别。" });
        return;
      }
      wx.navigateTo({ url: `/pages/discussion/detail?topicId=${topicId}&postNumber=${postNumber}`,
        fail: () => { if (this.noticeVisible !== false && (this.noticeEpoch || 0) === operation.epoch &&
          this.noticeSequence === operation.sequence && this.privateCurrent(context)) {
          this.setData({ message: "通知已读，但暂时无法打开讨论，请重试。" });
        } } });
    } finally {
      if (this.noticeInFlight === operation) {
        this.noticeInFlight = null;
        if (this.noticeVisible !== false && this.privateCurrent(context)) this.setData({ openingNotice: "" });
      }
    }
  },
  openReply(event) {
    if (!this.privateContext()) return;
    const topicId = Number(event.currentTarget.dataset.topic);
    const postNumber = Number(event.currentTarget.dataset.post);
    if (!Number.isInteger(topicId) || topicId < 1 || !Number.isInteger(postNumber) || postNumber < 1) {
      this.setData({ message: "这条回复暂时无法定位，请刷新本人发布列表。" });
      return;
    }
    wx.navigateTo({ url: `/pages/discussion/detail?topicId=${topicId}&postNumber=${postNumber}` });
  },
  openTopic(event) {
    if (this.noticeVisible === false || !this.privateContext()) return;
    const topicId = Number(event.currentTarget.dataset.topic);
    const topic = this.data.topics.find((item) => item.topicId === topicId);
    if (!Number.isSafeInteger(topicId) || topicId < 1 || !topic || topic.state !== "published" || topic.publiclyListed !== true) {
      this.setData({ message: "主题目前不能公开查看，请刷新本人发布列表。" });
      return;
    }
    wx.navigateTo({ url: `/pages/discussion/detail?topicId=${topicId}&postNumber=1` });
  },
  editReason(event) {
    this.clearAppealMessage();
    this.setData({ reason: event.detail.value, appealMessage: "" });
  },
  editDecision(event) {
    this.clearAppealMessage();
    this.setData({ decisionId: event.detail.value, appealMessage: "" });
  },
  useDecision(event) {
    this.clearAppealMessage();
    this.setData({ decisionId: event.currentTarget.dataset.id, appealMessage: "" });
  },
  clearAppealMessage() {
    if (!this.data.appealMessage) return;
    this.setData({ message: this.data.message === this.data.appealMessage ? "" : this.data.message, appealMessage: "" });
  },
  showAppealMessage(message) {
    this.setData({ message, appealMessage: message });
  },
  async appeal() {
    const context = this.privateContext();
    if (!context) return;
    if (this.appealInFlight && this.privateCurrent(this.appealInFlight)) return;
    this.appealInFlight = context;
    const submitted = appealBody({ decisionId: this.data.decisionId, reason: this.data.reason });
    this.clearAppealMessage();
    this.setData({ appealSending: true, appealMessage: "" });
    try {
      const result = await request("/api/v1/me/appeals", {
        method: "POST",
        json: submitted
      });
      if (!this.privateCurrent(context)) return;
      if (!result.ok) {
        this.showAppealMessage(result.status === 0 || result.status >= 500
          ? "申诉结果尚未确认，理由已保留；请先核对已有申诉。"
          : (result.error && result.error.message) || "申诉没有提交。");
        return;
      }
      const body = result.body;
      if (!body || typeof body.appealId !== "string" || !body.appealId || typeof body.duplicate !== "boolean" ||
          (!body.duplicate && body.state !== "open")) {
        this.showAppealMessage("申诉结果未确认，理由已保留，请核对后再操作。");
        return;
      }
      if (body.duplicate) {
        this.showAppealMessage("已有申诉，本次理由未另行提交；请保存理由并核对已有申诉。");
        return;
      }
      try {
        await this.refresh();
      } catch (_) {
        if (this.privateCurrent(context)) this.showAppealMessage("先前申诉已提交，但状态刷新失败；请核对当前输入。");
        return;
      }
      if (this.privateCurrent(context)) this.showAppealMessage(
        this.data.decisionId === submitted.decisionId && this.data.reason === submitted.reason
          ? `申诉 ${body.appealId} 已交给另一位站务。`
          : `先前填写的申诉 ${body.appealId} 已提交，当前修改未提交。`);
    } finally {
      if (this.appealInFlight === context) {
        this.appealInFlight = null;
        if (this.privateCurrent(context)) this.setData({ appealSending: false });
      }
    }
  }
});
