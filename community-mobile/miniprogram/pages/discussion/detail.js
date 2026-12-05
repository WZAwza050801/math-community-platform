const { demo, findFloor } = require("../../utils/logic");
const { shareCard } = require("../../utils/client");
const { loadSession, origin, request } = require("../../utils/net");
const { discussionView } = require("../../utils/read_model");
const { readLifecycle } = require("../../utils/read_lifecycle");
const { contentLink } = require("../../utils/content_links");
const { publicAttachments, attachmentMode } = require("../../utils/attachments");
const { associationPage } = require("../../utils/published_catalog");

function fixtureMode() {
  const app = getApp();
  return Boolean(app && app.globalData && app.globalData.useFixture);
}

function positiveId(value) {
  if (!/^\d+$/.test(String(value || ""))) return null;
  const number = Number(value);
  return Number.isSafeInteger(number) && number > 0 ? number : null;
}

function readIdentity() {
  try {
    const session = loadSession();
    if (!session || typeof session !== 'object') return null;
    const token = session.token || null;
    const owner = session.user && session.user.forumUserId || null;
    if ((token && (typeof token !== 'string' || typeof owner !== 'string')) || (!token && owner)) return null;
    return { token, owner, generation: session.generation || 0 };
  } catch (_) { return null; }
}

function sameIdentity(first, second) {
  return Boolean(first && second && first.token === second.token && first.owner === second.owner &&
    first.generation === second.generation);
}

Page({
  data: { ...discussionView(null), showNewsFallback: false, attachmentBusy: false, likeBusy: false, likeStatus: 'idle', publishedLinks: [], publishedNextPage: null, publishedBusy: false, publishedStatus: '' },
  ...readLifecycle(
    (page) => {
      page.attachmentSequence = (page.attachmentSequence || 0) + 1;
      page.attachmentInFlight = false;
      page.likeStatusSequence = (page.likeStatusSequence || 0) + 1;
      return { title: "", topicKindLabel: "", posts: [], targetState: "loading", targetPostNumber: page.postNumber, problemUid: "", problemUids: [], publishedLinks: [], publishedNextPage: null, publishedBusy: false, publishedStatus: "", message: "", notice: "", attachmentBusy: false, likeBusy: Boolean(page.likeInFlight), likeStatus: 'idle' };
    },
    { ...discussionView(null, "数据来源已变化，请重试。"), publishedLinks: [], publishedNextPage: null, publishedBusy: false, publishedStatus: "", notice: "" }
  ),
  clearDiscussion(message) {
    this.readEpoch++;
    this.discussionIdentity = null;
    this.publishedTicket = null;
    this.attachmentSequence = (this.attachmentSequence || 0) + 1;
    this.attachmentInFlight = false;
    this.likeStatusSequence = (this.likeStatusSequence || 0) + 1;
    this.setData({ ...discussionView(null, message), publishedLinks: [], publishedNextPage: null,
      publishedBusy: false, publishedStatus: '', attachmentBusy: false,
      likeBusy: Boolean(this.likeInFlight), likeStatus: 'idle', notice: '', readLoading: false });
  },
  currentDiscussion() {
    if (!this.readVisible || this.data.readLoading || this.data.targetState !== 'visible') return false;
    if (origin() !== this.discussionServer || fixtureMode() !== this.discussionFixture) {
      this.clearDiscussion('数据来源已变化，请重新加载。');
      return false;
    }
    if (!fixtureMode() && !sameIdentity(this.discussionIdentity, readIdentity())) {
      this.clearDiscussion('账号或会话已变化，请重新加载。');
      return false;
    }
    return true;
  },
  onHide() {
    this.readVisible = false;
    this.clearDiscussion('返回后重新核对讨论。');
  },
  onLoad(query) {
    this.initRead();
    this.topicId = positiveId(query.topicId);
    this.postNumber = positiveId(query.postNumber);
    this.setData({ showNewsFallback: getCurrentPages().length === 1 });
    return this.reload();
  },
  onShareAppMessage() {
    const card = shareCard({ kind: "discussion", topicId: this.topicId, postNumber: this.postNumber });
    if (!card) return { title: "数学社区", path: "/pages/news/index" };
    const visible = this.currentDiscussion()
      && (this.data.posts || []).some((post) => Number(post.postNumber) === this.postNumber);
    return {
      title: visible && this.data.title ? `${this.data.title} · 第 ${this.postNumber} 楼` : "数学社区讨论",
      ...card
    };
  },
  goNews() {
    wx.switchTab({ url: "/pages/news/index" });
  },
  async reload() {
    const ticket = this.beginRead();
    const identity = readIdentity();
    this.discussionIdentity = null;
    const topicId = this.topicId;
    const postNumber = this.postNumber;
    if (!topicId || !postNumber) {
      this.setData({ ...discussionView(null, "讨论链接不完整，请从首页重新打开。"), readLoading: false });
      return;
    }
    if (fixtureMode()) {
      if (topicId !== 102) {
        this.setData({ title: "", posts: [], targetState: "missing", targetPostNumber: postNumber, message: "这个讨论已经撤下或不存在。", readLoading: false });
        return;
      }
      const floor = findFloor(topicId, postNumber);
      const view = discussionView({ ...demo.discussion102, targetPostNumber: postNumber, targetState: floor ? "visible" : "missing" });
      this.showDiscussion(view, ticket);
      return;
    }
    if (!identity) {
      this.setData({ ...discussionView(null, '账号或会话无法核对，请重新加载。'), readLoading: false });
      return;
    }
    const result = await request(`/api/v1/discussions/${topicId}?postNumber=${postNumber}`);
    if (!this.acceptRead(ticket)) return;
    if (!sameIdentity(identity, readIdentity())) {
      this.setData({ ...discussionView(null, '账号或会话已变化，请重新加载。'), readLoading: false });
      return;
    }
    this.discussionIdentity = identity;
    const view = discussionView(result.ok ? result.body : null, result.error && result.error.message);
    this.showDiscussion(view, ticket);
    if (result.ok && view.targetState === 'visible' && view.posts.some(post => Number(post.postNumber) === postNumber)) {
      this.publishedTicket = ticket;
      void this.fetchPublishedPage(0, ticket, identity);
    }
  },
  async fetchPublishedPage(page, ticket, identity) {
    if (!this.acceptRead(ticket) || !sameIdentity(identity, readIdentity()) || this.data.publishedBusy) return;
    this.setData({ publishedBusy: true, publishedStatus: '' });
    let result;
    try { result = await request(`/api/v1/discussions/${this.topicId}/published-problems?page=${page}`); }
    catch (_) { result = { ok: false, status: 0 }; }
    if (!this.acceptRead(ticket)) return;
    if (!sameIdentity(identity, readIdentity())) {
      this.clearDiscussion('账号或会话已变化，请重新加载。');
      return;
    }
    // A rejected association read cannot confirm that the already displayed floor is still readable.
    if (result.status === 401 || result.status === 403) {
      this.clearDiscussion('账号或阅读权限无法核对，请重新加载。');
      return;
    }
    if (!result.ok) {
      this.setData({ publishedLinks: [], publishedNextPage: null, publishedBusy: false,
        publishedStatus: result.status === 404 ? '' : '已批准问题暂不可用，请重新打开讨论。' });
      return;
    }
    const parsed = associationPage(result.body, page);
    const previous = page === 0 ? [] : this.data.publishedLinks;
    const seen = new Set(previous.map(item => item.problemId));
    if (!parsed || parsed.items.some(item => seen.has(item.problemId))) {
      this.setData({ publishedLinks: [], publishedNextPage: null, publishedBusy: false, publishedStatus: '已批准问题数据无法核对，请重新打开讨论。' });
      return;
    }
    this.setData({ publishedLinks: previous.concat(parsed.items), publishedNextPage: parsed.nextPage,
      publishedBusy: false, publishedStatus: '' });
  },
  loadMorePublished() {
    if (!this.currentDiscussion()) return;
    const next = this.data.publishedNextPage;
    if (!Number.isSafeInteger(next) || next < 1 || !this.publishedTicket || !this.discussionIdentity) return;
    return this.fetchPublishedPage(next, this.publishedTicket, this.discussionIdentity);
  },
  openPublishedProblem(event) {
    const uid = event.currentTarget.dataset.uid;
    if (!this.currentDiscussion() || !this.publishedTicket || !this.acceptRead(this.publishedTicket) ||
        !(this.data.publishedLinks || []).some(item => item.problemId === uid)) return;
    wx.navigateTo({ url: `/pages/published/detail?uid=${encodeURIComponent(uid)}&topicId=${this.topicId}&postNumber=${this.postNumber}` });
  },
  showDiscussion(view, ticket) {
    this.discussionServer = ticket.server;
    this.discussionFixture = ticket.fixture;
    let handle = '';
    try { const session = loadSession(); handle = session.token && session.user && session.user.handle || ''; } catch (_) {}
    const posts = (view.posts || []).map((post) => ({ ...post, canCorrect: Boolean(handle && post.author &&
      post.author.handle === handle && Number.isSafeInteger(post.version) && post.version > 0) }));
    this.setData({ ...view, posts, readLoading: false }, () => {
      if (this.acceptRead(ticket) && view.targetState === "visible" &&
          view.posts.some((post) => Number(post.postNumber) === this.postNumber) &&
          typeof wx.pageScrollTo === "function") {
        wx.pageScrollTo({ selector: `#post-${this.postNumber}`, duration: 0 });
      }
    });
    void this.refreshMyLikes();
  },
  async refreshMyLikes() {
    const sequence = this.likeStatusSequence = (this.likeStatusSequence || 0) + 1;
    const epoch = this.readEpoch;
    const server = origin();
    const clear = () => (this.data.posts || []).map(({ myLiked, ...post }) => post);
    this.setData({ posts: clear(), likeStatus: 'idle' });
    if (!this.readVisible || this.data.readLoading || fixtureMode() || !this.topicId || !(this.data.posts || []).length) return;
    if (this.likeInFlight) { this.setData({ likeStatus: 'unavailable' }); return; }
    let session;
    try { session = loadSession(); } catch (_) { this.setData({ likeStatus: 'unavailable' }); return; }
    if (!session?.token || !session.user?.forumUserId) return;
    const current = () => {
      try {
        if (!this.readVisible || this.readEpoch !== epoch || this.likeStatusSequence !== sequence || origin() !== server) return false;
        const next = loadSession();
        return next?.token === session.token && next.generation === session.generation && next.user?.forumUserId === session.user.forumUserId;
      } catch (_) { return false; }
    };
    this.setData({ likeStatus: 'loading' });
    try {
      const result = await request(`/api/v1/me/discussions/${this.topicId}/likes`);
      if (!current()) {
        if (this.readVisible && this.readEpoch === epoch && this.likeStatusSequence === sequence) this.setData({ likeStatus: 'unavailable' });
        return;
      }
      if (result.status === 401) {
        this.clearDiscussion('账号或会话已失效，请重新加载。');
        return;
      }
      const ids = result.body?.likedPostNumbers;
      if (!result.ok || result.body?.topicId !== this.topicId || !Array.isArray(ids) ||
          ids.some(id => !Number.isSafeInteger(id) || id < 1) || new Set(ids).size !== ids.length) {
        this.setData({ likeStatus: 'unavailable' });
        return;
      }
      const liked = new Set(ids);
      this.setData({ posts: (this.data.posts || []).map(post => ({ ...post, myLiked: liked.has(Number(post.postNumber)) })), likeStatus: 'ready' });
    } catch (_) { if (current()) this.setData({ likeStatus: 'unavailable' }); }
  },
  openProblem(event) {
    if (!this.currentDiscussion()) return;
    const uid = event.currentTarget.dataset.uid;
    const visible = this.data.targetState === "visible" &&
      (this.data.posts || []).some((post) => Number(post.postNumber) === this.postNumber);
    if (!visible || !(this.data.problemUids || []).includes(uid)) return;
    wx.navigateTo({ url: `/pages/problems/detail?uid=${encodeURIComponent(uid)}&topicId=${this.topicId}&postNumber=${this.postNumber}` });
  },
  openAuthor(event) {
    if (!this.currentDiscussion()) return;
    const number = positiveId(event.currentTarget.dataset.number);
    const post = (this.data.posts || []).find((item) => Number(item.postNumber) === number);
    const handle = post && post.author && post.author.handle;
    if (typeof handle !== "string" || !/^[a-z0-9-]{3,32}$/.test(handle)) return;
    wx.navigateTo({ url: `/pages/user/index?handle=${encodeURIComponent(handle)}` });
  },
  question(event) {
    if (!this.currentDiscussion()) return;
    const number = event.currentTarget.dataset.number;
    const excerpt = encodeURIComponent(event.currentTarget.dataset.excerpt || "");
    wx.navigateTo({
      url: `/pages/composer/index?mode=question&topicId=${this.topicId}&postNumber=${number}&excerpt=${excerpt}`
    });
  },
  correctFloor(event) {
    if (!this.currentDiscussion()) return;
    const number = positiveId(event.currentTarget.dataset.number);
    const post = (this.data.posts || []).find((item) => Number(item.postNumber) === number);
    let session;
    try { session = loadSession(); } catch (_) { return; }
    if (!session.user || !session.token || !post || !post.author || post.author.handle !== session.user.handle ||
        !Number.isSafeInteger(post.version) || post.version < 1) return;
    wx.navigateTo({ url: `/pages/correction/index?topicId=${this.topicId}&postNumber=${number}` });
  },
  openQuote(event) {
    if (!this.currentDiscussion()) return;
    const number = positiveId(event.currentTarget.dataset.number);
    const post = (this.data.posts || []).find((item) => Number(item.postNumber) === number);
    const quote = post && post.quoteRef;
    if (!quote || quote.state !== 'visible' || !positiveId(quote.topicId) || !positiveId(quote.postNumber)) return;
    wx.navigateTo({ url: `/pages/discussion/detail?topicId=${quote.topicId}&postNumber=${quote.postNumber}` });
  },
  copyFloorSource(event) {
    if (!this.currentDiscussion()) return;
    const number = positiveId(event.currentTarget.dataset.number);
    const post = (this.data.posts || []).find((item) => Number(item.postNumber) === number);
    if (!post || typeof post.sourceMarkdown !== 'string') return;
    wx.setClipboardData({ data: post.sourceMarkdown });
  },
  async openAttachment(event) {
    if (!this.currentDiscussion() || this.attachmentInFlight) return;
    const number = positiveId(event.currentTarget.dataset.number);
    const id = event.currentTarget.dataset.id;
    const post = (this.data.posts || []).find((item) => Number(item.postNumber) === number);
    const attachment = post && publicAttachments(post.attachments).find((item) => item.id === id);
    if (!attachment) return;
    if (fixtureMode()) {
      this.setData({ notice: '离线演示不含附件文件，请连接网站后查看。' });
      return;
    }
    const operation = ++this.attachmentSequence;
    const epoch = this.readEpoch;
    const server = origin();
    const identity = readIdentity();
    if (!sameIdentity(this.discussionIdentity, identity)) {
      this.clearDiscussion('账号或会话已变化，请重新加载。');
      return;
    }
    const current = () => this.readVisible && this.readEpoch === epoch &&
      this.attachmentSequence === operation && origin() === server && !fixtureMode() &&
      sameIdentity(identity, readIdentity());
    this.attachmentInFlight = true;
    this.setData({ attachmentBusy: true, notice: '正在核对附件…' });
    let tempFilePath = null;
    let handedOff = false;
    const discardTempFile = () => {
      if (!tempFilePath) return;
      const path = tempFilePath;
      tempFilePath = null;
      try {
        const fs = wx.getFileSystemManager();
        if (typeof fs.unlink === 'function') fs.unlink({ filePath: path, fail() {} });
      } catch (_) { /* WeChat owns temporary-file lifetime if cleanup is unavailable. */ }
    };
    try {
      const result = await request(`/api/v1/discussions/${this.topicId}?postNumber=${number}`);
      if (!current()) return;
      if (result.status === 401 || result.status === 403) {
        this.clearDiscussion('账号或阅读权限无法核对，请重新加载。');
        return;
      }
      const fresh = result.ok && result.body;
      if (!fresh || !fresh.topic || Number(fresh.topic.id) !== this.topicId || fresh.targetState !== 'visible' ||
          Number(fresh.targetPostNumber) !== number || !Array.isArray(fresh.posts)) {
        this.setData({ notice: '附件不可用或无法核对，请刷新后重试。' });
        return;
      }
      const currentPost = fresh.posts.find((item) => Number(item.topicId) === this.topicId && Number(item.postNumber) === number);
      const currentAttachment = currentPost && publicAttachments(currentPost.attachments)
        .find((item) => item.id === id && item.mediaType === attachment.mediaType);
      if (!currentAttachment) {
        this.setData({ notice: '附件已撤下或不可用，请刷新后重试。' });
        return;
      }
      const mode = attachmentMode(currentAttachment.mediaType);
      if (!mode) {
        this.setData({ notice: '此类附件请在网页版下载。' });
        return;
      }
      const downloaded = await new Promise((resolve, reject) => wx.downloadFile({
        url: `${server.replace(/\/+$/, '')}${currentAttachment.contentPath}`,
        ...(identity.token ? { header: { Authorization: `Bearer ${identity.token}` } } : {}),
        timeout: 60000, success: resolve, fail: reject
      }));
      if (downloaded && typeof downloaded.tempFilePath === 'string' && downloaded.tempFilePath) {
        tempFilePath = downloaded.tempFilePath;
      }
      if (!current()) return;
      if (downloaded && (downloaded.statusCode === 401 || downloaded.statusCode === 403)) {
        this.clearDiscussion('账号或阅读权限无法核对，请重新加载。');
        return;
      }
      if (!downloaded || downloaded.statusCode !== 200 || typeof downloaded.tempFilePath !== 'string' || !downloaded.tempFilePath) {
        this.setData({ notice: '附件已撤下或下载失败，请刷新后重试。' });
        return;
      }
      const info = await new Promise((resolve, reject) => wx.getFileSystemManager().getFileInfo({
        filePath: downloaded.tempFilePath, success: resolve, fail: reject
      }));
      if (!current()) return;
      if (!info || !Number.isSafeInteger(info.size) || info.size !== currentAttachment.size) {
        this.setData({ notice: '附件大小无法核对，请刷新后重试。' });
        return;
      }
      const fail = () => {
        discardTempFile();
        if (current()) this.setData({ notice: '附件暂时无法打开，请返回后重试。' });
      };
      this.setData({ notice: '' });
      if (mode === 'image') {
        wx.previewImage({ urls: [downloaded.tempFilePath], showmenu: false, fail });
      } else {
        wx.openDocument({ filePath: downloaded.tempFilePath, fileType: mode, showMenu: false, fail });
      }
      handedOff = true;
    } catch (_) {
      if (current()) this.setData({ notice: '附件下载或预览失败，请检查网络后重试。' });
    } finally {
      if (!handedOff) discardTempFile();
      if (this.attachmentSequence === operation) {
        this.attachmentInFlight = false;
        if (current()) this.setData({ attachmentBusy: false });
        else if (this.readVisible && this.readEpoch === epoch && !sameIdentity(identity, readIdentity())) {
          this.clearDiscussion('账号或会话已变化，请重新加载。');
        }
        else if (this.readVisible && this.readEpoch === epoch && (origin() !== server || fixtureMode())) {
          this.clearDiscussion('数据来源已变化，请重试。');
        }
      }
    }
  },
  openContentLink(event) {
    if (!this.currentDiscussion()) return;
    const number = positiveId(event.currentTarget.dataset.number);
    const blockIndex = Number(event.currentTarget.dataset.block);
    const linkIndex = Number(event.currentTarget.dataset.link);
    if (!Number.isInteger(blockIndex) || !Number.isInteger(linkIndex) || blockIndex < 0 || linkIndex < 0) return;
    const post = (this.data.posts || []).find((item) => Number(item.postNumber) === number);
    const block = post && (post.contentBlocks || [])[blockIndex];
    const item = block && (block.links || [])[linkIndex];
    const target = item && contentLink(item.href);
    if (!target) return;
    const epoch = this.readEpoch;
    if (target.kind === 'copy') {
      wx.setClipboardData({ data: target.href, fail: () => {
        if (this.readVisible && this.readEpoch === epoch) this.setData({ notice: '复制链接失败，请重试。' });
      } });
      return;
    }
    let url;
    if (target.kind === 'problem') url = `/pages/problems/detail?uid=${target.id}&topicId=${this.topicId}&postNumber=${number}`;
    if (target.kind === 'source') url = `/pages/source/index?id=${target.id}&topicId=${this.topicId}&postNumber=${number}`;
    if (target.kind === 'news') url = `/pages/news/detail?slug=${target.id}`;
    if (target.kind === 'discussion') url = `/pages/discussion/detail?topicId=${target.topicId}&postNumber=${target.postNumber}`;
    if (url) wx.navigateTo({ url, fail: () => {
      if (this.readVisible && this.readEpoch === epoch) this.setData({ notice: '链接暂时无法打开，请返回后重试。' });
    } });
  },
  report(event) {
    if (!this.currentDiscussion()) return;
    wx.navigateTo({
      url: `/pages/report/index?topicId=${this.topicId}&postNumber=${event.currentTarget.dataset.number}`
    });
  },
  async likeFloor(event) {
    if (!this.currentDiscussion() || this.likeInFlight) return;
    const postNumber = positiveId(event.currentTarget.dataset.number);
    const action = String(event.currentTarget.dataset.desired);
    if (!postNumber || !['0', '1'].includes(action) || !(this.data.posts || []).some(post => Number(post.postNumber) === postNumber)) return;
    const desired = action === '1';
    const epoch = this.readEpoch;
    let session;
    try { session = loadSession(); } catch (_) {
      this.setData({ notice: '本机登录状态暂时无法读取，请重试。' });
      return;
    }
    if (!session || !session.user || !session.token) {
      wx.navigateTo({ url: "/pages/auth/index" });
      return;
    }
    const server = origin();
    const operation = this.likeSequence = (this.likeSequence || 0) + 1;
    this.likeStatusSequence = (this.likeStatusSequence || 0) + 1;
    let refreshStatus = false;
    const current = () => {
      try {
        if (!this.readVisible || epoch !== this.readEpoch || this.likeSequence !== operation || origin() !== server) return false;
        const next = loadSession();
        return next && next.token === session.token && next.generation === session.generation &&
          next.user?.forumUserId === session.user.forumUserId;
      } catch (_) { return false; }
    };
    this.likeInFlight = true;
    this.setData({ likeBusy: true, likeStatus: 'loading', notice: '' });
    try {
      const result = await request(`/api/v1/discussions/${this.topicId}/posts/${postNumber}/like`, {
        method: "POST", json: { desired }
      });
      if (!current()) return;
      if (result.status === 401) {
        this.clearDiscussion('账号或会话已失效，请重新加载。');
        return;
      }
      if (!result.ok) {
        this.setData({ likeStatus: 'unavailable', notice: result.status === 0 || result.status >= 500
          ? '操作结果未确认，请重试相同操作。'
          : (result.error && result.error.message) || '操作未完成，请重试。' });
        return;
      }
      if (result.body?.liked !== desired || !Number.isSafeInteger(result.body?.likeCount) || result.body.likeCount < 0) {
        this.setData({ likeStatus: 'unavailable', notice: '操作结果无法核对，请重试相同操作。' });
        return;
      }
      const posts = (this.data.posts || []).map((post) => Number(post.postNumber) === postNumber
        ? { ...post, likeCount: result.body.likeCount } : post);
      this.setData({ posts, notice: `${desired ? '已赞同' : '已取消赞同'}第 ${postNumber} 楼，当前赞同 ${result.body.likeCount}。` });
      refreshStatus = true;
    } catch (_) {
      if (current()) this.setData({ likeStatus: 'unavailable', notice: '操作结果未确认，请重试相同操作。' });
    } finally {
      if (this.likeSequence === operation) {
        this.likeInFlight = false;
        if (this.readVisible) {
          this.setData({ likeBusy: false });
          if (refreshStatus && current()) void this.refreshMyLikes();
        }
      }
    }
  },
  async blockAuthor(event) {
    if (!this.currentDiscussion()) return;
    const handle = event.currentTarget.dataset.handle;
    const epoch = this.readEpoch;
    if (!loadSession().user) {
      wx.navigateTo({ url: "/pages/auth/index" });
      return;
    }
    const result = await request(`/api/v1/me/blocks/${handle}`, { method: "PUT" });
    if (!this.readVisible || epoch !== this.readEpoch || !this.currentDiscussion()) return;
    if (result.status === 401) {
      this.clearDiscussion('账号或会话已失效，请重新加载。');
      return;
    }
    this.setData({
      notice: result.ok
        ? `已屏蔽 ${handle}。公开讨论仍可阅读，对方风评没有变化。`
        : ((result.error && result.error.message) || "没有屏蔽。")
    });
  }
});
