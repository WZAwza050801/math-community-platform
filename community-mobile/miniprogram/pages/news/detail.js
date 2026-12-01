const { demo } = require("../../utils/logic");
const { shareCard } = require("../../utils/client");
const { request } = require("../../utils/net");
const { newsDetailView } = require("../../utils/read_model");
const { readLifecycle } = require("../../utils/read_lifecycle");

function fixtureMode() {
  const app = getApp();
  return Boolean(app && app.globalData && app.globalData.useFixture);
}

Page({
  data: { missing: false, item: null, problemUid: "", floorTopic: null, floorPost: null, message: "", showNewsFallback: false },
  ...readLifecycle(
    { missing: true, item: null, problemUid: "", floorTopic: null, floorPost: null, message: "正在核查新闻…" },
    newsDetailView(null, "数据来源已变化，请重试。")
  ),
  onLoad(query) {
    this.initRead();
    this.slug = typeof query.slug === "string" ? query.slug.trim() : "";
    this.setData({ showNewsFallback: getCurrentPages().length === 1 });
    return this.reload();
  },
  onShareAppMessage() {
    const card = shareCard({ kind: "news", slug: this.slug });
    if (!card) return { title: "数学社区", path: "/pages/news/index" };
    const title = !this.data.missing && this.data.item && this.data.item.title
      ? this.data.item.title
      : "数学社区新闻";
    return { title, ...card };
  },
  goNews() {
    wx.switchTab({ url: "/pages/news/index" });
  },
  async reload() {
    const ticket = this.beginRead();
    if (!this.slug) {
      this.setData({ ...newsDetailView(null, "新闻链接不完整，请从首页重新打开。"), readLoading: false });
      return;
    }
    if (fixtureMode()) {
      const item = demo.home.news.find((row) => row.slug === this.slug) || null;
      const view = newsDetailView(item ? {
        ...item,
        problemUids: this.slug === "news-demo-01" ? ["Q-A"] : [],
        discussion: this.slug === "news-demo-01" ? { topicId: 102, postNumber: 3 } : null
      } : null);
      this.setData({ ...view, readLoading: false });
      return;
    }
    const result = await request(`/api/v1/news/${encodeURIComponent(this.slug)}`);
    if (!this.acceptRead(ticket)) return;
    this.setData({ ...newsDetailView(result.ok ? result.body : null, result.error && result.error.message), readLoading: false });
  },
  openProblem() {
    wx.navigateTo({ url: `/pages/problems/detail?uid=${this.data.problemUid}` });
  },
  openFloor() {
    wx.navigateTo({ url: `/pages/discussion/detail?topicId=${this.data.floorTopic}&postNumber=${this.data.floorPost}` });
  }
});
