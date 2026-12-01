const { demo } = require("../../utils/logic");
const { origin, request } = require("../../utils/net");
const { homeView } = require("../../utils/read_model");
const { readLifecycle } = require("../../utils/read_lifecycle");

function fixtureMode() {
  const app = getApp();
  return Boolean(app && app.globalData && app.globalData.useFixture);
}

Page({
  data: homeView(null, "", "loading"),
  ...readLifecycle(
    homeView(null, "", "loading"),
    homeView(null, "数据来源已变化，请重试。")
  ),
  onLoad() {
    this.initRead();
    this.homeSource = null;
    return this.reload();
  },
  async reload() {
    const ticket = this.beginRead();
    this.homeSource = null;
    if (fixtureMode()) {
      this.homeSource = { server: ticket.server, fixture: ticket.fixture };
      this.setData({ ...homeView(demo.home), readLoading: false });
      return;
    }
    const result = await request("/api/v1/home");
    if (!this.acceptRead(ticket)) return;
    this.homeSource = { server: ticket.server, fixture: ticket.fixture };
    const body = result.body;
    const valid = result.ok && body && Array.isArray(body.news) && Array.isArray(body.topTopics) &&
      body.news.every((item) => item && typeof item === "object" && !Array.isArray(item)) &&
      body.topTopics.every((item) => item && typeof item === "object" && !Array.isArray(item)) &&
      (body.topicsState === undefined || ["ok", "unavailable"].includes(body.topicsState));
    const view = valid ? homeView(body) : homeView(null,
      result.ok ? "首页数据暂时无法核对，请重试。" : result.error && result.error.message);
    this.setData({ ...view, readLoading: false });
  },
  canOpenHome() {
    return this.readVisible && !this.data.readLoading && this.homeSource &&
      this.homeSource.server === origin() && this.homeSource.fixture === fixtureMode();
  },
  openNews(event) {
    const slug = event.currentTarget.dataset.slug;
    if (!this.canOpenHome() || this.data.newsState !== "ok" || typeof slug !== "string" ||
        !/^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$/.test(slug) || !this.data.news.some((item) => item.slug === slug)) return;
    wx.navigateTo({ url: `/pages/news/detail?slug=${encodeURIComponent(slug)}` });
  },
  openTopic(event) {
    const raw = event.currentTarget.dataset.id;
    const id = Number(raw);
    if (!this.canOpenHome() || this.data.topicsState !== "ok" || !/^\d+$/.test(String(raw || "")) ||
        !Number.isSafeInteger(id) || id < 1 || !this.data.topics.some((item) => Number(item.id) === id)) return;
    wx.navigateTo({ url: `/pages/discussion/detail?topicId=${id}&postNumber=1` });
  },
  openCommunity(event) {
    const slug = event.currentTarget.dataset.slug;
    if (!this.canOpenHome() || this.data.topicsState !== "ok" || typeof slug !== "string" ||
        !/^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$/.test(slug) || !this.data.topics.some((item) => item.communitySlug === slug)) return;
    wx.navigateTo({ url: `/pages/community/detail?slug=${encodeURIComponent(slug)}` });
  }
});
