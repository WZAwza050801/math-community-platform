const { request } = require("../../utils/net");
const { shareCard } = require("../../utils/client");
const { problemView } = require("../../utils/read_model");
const { demo } = require("../../utils/logic");
const { readLifecycle } = require("../../utils/read_lifecycle");

function fixtureMode() {
  const app = getApp();
  return Boolean(app && app.globalData && app.globalData.useFixture);
}

function positiveId(value) {
  if (!/^\d+$/.test(String(value || ""))) return null;
  const number = Number(value);
  return Number.isSafeInteger(number) && number > 0 ? number : null;
}

Page({
  data: { item: null, message: "", sourceId: "", floorTopic: null, floorPost: null, returningToOrigin: false, otherDiscussions: [], showNewsFallback: false },
  ...readLifecycle(
    { item: null, message: "正在核查问题…", sourceId: "", floorTopic: null, floorPost: null, returningToOrigin: false, otherDiscussions: [] },
    problemView(null, "数据来源已变化，请重试。")
  ),
  onLoad(query) {
    this.initRead();
    this.uid = typeof query.uid === "string" ? query.uid.trim() : "";
    this.returnOrigin = { topicId: positiveId(query.topicId), postNumber: positiveId(query.postNumber) };
    this.setData({ showNewsFallback: getCurrentPages().length === 1 });
    return this.reload();
  },
  onShareAppMessage() {
    const card = shareCard({ kind: "problem", problemUid: this.uid });
    if (!card) return { title: "数学社区", path: "/pages/news/index" };
    const title = this.data.item && this.data.item.title
      ? `${this.data.item.problemUid} ${this.data.item.title}`
      : "数学社区开放问题";
    return { title, ...card };
  },
  goNews() {
    wx.switchTab({ url: "/pages/news/index" });
  },
  copyStatement() {
    const statement = this.data.item && this.data.item.statement;
    if (typeof statement === 'string' && statement) wx.setClipboardData({ data: statement });
  },
  async reload() {
    const ticket = this.beginRead();
    if (!this.uid) {
      this.setData({ ...problemView(null, "问题链接不完整，请从列表重新打开。"), readLoading: false });
      return;
    }
    if (fixtureMode()) {
      this.setData({ ...problemView(this.uid === "Q-A" ? demo.problemQA : null, null, this.returnOrigin), readLoading: false });
      return;
    }
    const result = await request(`/api/v1/problems/${encodeURIComponent(this.uid)}`);
    if (!this.acceptRead(ticket)) return;
    this.setData({ ...problemView(result.ok ? result.body : null, result.error && result.error.message, this.returnOrigin), readLoading: false });
  },
  openSource() {
    if (!this.data.sourceId) return;
    const returnPath = this.data.returningToOrigin && this.data.floorTopic && this.data.floorPost
      ? `&topicId=${this.data.floorTopic}&postNumber=${this.data.floorPost}`
      : "";
    wx.navigateTo({ url: `/pages/source/index?id=${encodeURIComponent(this.data.sourceId)}${returnPath}` });
  },
  openEventSource(event) {
    const id = event.currentTarget.dataset.id;
    const entry = this.data.item && (this.data.item.events || []).find((item) => item.id === id);
    if (entry && entry.sourceTarget) {
      const returnPath = entry.sourceTarget.startsWith("/pages/source/index?") && this.data.returningToOrigin
        ? `&topicId=${this.data.floorTopic}&postNumber=${this.data.floorPost}` : "";
      wx.navigateTo({ url: entry.sourceTarget + returnPath });
    }
  },
  openFloor() {
    if (!this.data.floorTopic) return;
    if (this.data.returningToOrigin) {
      const pages = getCurrentPages();
      for (let index = pages.length - 2; index >= 0; index -= 1) {
        const page = pages[index];
        const query = page.query || {};
        if (page.route === "pages/discussion/detail" && Number(page.topicId || query.topicId) === this.data.floorTopic &&
            Number(page.postNumber || query.postNumber) === this.data.floorPost) {
          wx.navigateBack({ delta: pages.length - 1 - index });
          return;
        }
      }
    }
    wx.navigateTo({ url: `/pages/discussion/detail?topicId=${this.data.floorTopic}&postNumber=${this.data.floorPost}` });
  },
  openRelatedFloor(event) {
    if (!this.readVisible || this.data.readLoading) return;
    const topic = positiveId(event.currentTarget.dataset.topic);
    const post = positiveId(event.currentTarget.dataset.post);
    if (!this.data.otherDiscussions.some((item) => item.topicId === topic && item.postNumber === post)) return;
    wx.navigateTo({ url: `/pages/discussion/detail?topicId=${topic}&postNumber=${post}` });
  }
});
