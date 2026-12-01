const { demo } = require("../../utils/logic");
const { request } = require("../../utils/net");
const { sourceView } = require("../../utils/read_model");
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
  data: { source: null, state: "loading", message: "", returnError: "" },
  ...readLifecycle(
    { source: null, state: "loading", message: "" },
    sourceView(null, "数据来源已变化，请重试。")
  ),
  onLoad(query) {
    this.initRead();
    this.id = typeof query.id === "string" ? query.id.trim() : "";
    this.returnTopicId = positiveId(query.topicId);
    this.returnPostNumber = positiveId(query.postNumber);
    if (!this.returnTopicId || !this.returnPostNumber) {
      this.returnTopicId = null;
      this.returnPostNumber = null;
    }
    this.setData({ returnPostNumber: this.returnPostNumber });
    return this.reload();
  },
  async reload() {
    const ticket = this.beginRead();
    if (!this.id) {
      this.setData({ ...sourceView(null, "来源链接不完整，请从问题重新打开。"), readLoading: false });
      return;
    }
    if (fixtureMode()) {
      const source = (demo.sourceDetails || []).find((item) => item.id === this.id);
      this.setData({ ...sourceView(source || null), readLoading: false });
      return;
    }
    const result = await request(`/api/v1/sources/${encodeURIComponent(this.id)}`);
    if (!this.acceptRead(ticket)) return;
    this.setData({ ...sourceView(result.ok ? result.body : null, result.error && result.error.message), readLoading: false });
  },
  back() {
    const pages = getCurrentPages();
    if (this.returnTopicId && this.returnPostNumber) {
      let targetIndex = -1;
      for (let index = pages.length - 2; index >= 0; index -= 1) {
        const page = pages[index];
        const query = page.query || {};
        if (page.route === "pages/discussion/detail"
          && Number(page.topicId || query.topicId) === this.returnTopicId
          && Number(page.postNumber || query.postNumber) === this.returnPostNumber) {
          targetIndex = index;
          break;
        }
      }
      if (targetIndex >= 0) {
        wx.navigateBack({ delta: pages.length - 1 - targetIndex });
        return;
      }
      const epoch = this.readEpoch;
      this.setData({ returnError: "" });
      wx.redirectTo({
        url: `/pages/discussion/detail?topicId=${this.returnTopicId}&postNumber=${this.returnPostNumber}`,
        fail: () => {
          if (this.readVisible && this.readEpoch === epoch) this.setData({ returnError: "无法返回该楼，请重试。" });
        }
      });
      return;
    }
    if (pages.length > 1) {
      wx.navigateBack({ delta: 1 });
    } else {
      wx.switchTab({ url: "/pages/news/index" });
    }
  }
});
