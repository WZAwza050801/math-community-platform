const { request } = require("../../utils/net");
const { readLifecycle } = require("../../utils/read_lifecycle");

const validHandle = (value) => typeof value === "string" && /^[a-z0-9-]{3,32}$/.test(value);

function profileView(body, handle) {
  if (!body || body.handle !== handle || typeof body.nickname !== "string" || !Array.isArray(body.contributions)) return null;
  return {
    handle,
    nickname: body.nickname,
    bio: typeof body.bio === "string" ? body.bio : "",
    researchAreas: Array.isArray(body.researchAreas) ? body.researchAreas.filter((item) => typeof item === "string") : [],
    campusBadge: body.campusBadge === true,
    publicTrustLevel: typeof body.publicTrustLevel === "string" ? body.publicTrustLevel : "暂不可用",
    contributions: body.contributions.filter((item) => item && Number.isSafeInteger(item.topicId) && item.topicId > 0 && typeof item.title === "string" &&
      (item.state === undefined || item.state === "published") && (item.visibility === undefined || item.visibility === "public"))
      .map((item) => ({ topicId: item.topicId, title: item.title }))
  };
}

Page({
  data: { profile: null, state: "loading", message: "" },
  ...readLifecycle(
    { profile: null, state: "loading", message: "" },
    { profile: null, state: "error", message: "数据来源已变化，请重试。" }
  ),
  onLoad(query) {
    this.initRead();
    this.handle = validHandle(query.handle) ? query.handle : null;
    return this.reload();
  },
  async reload() {
    const ticket = this.beginRead();
    if (!this.handle) {
      this.setData({ profile: null, state: "error", message: "个人资料链接无效，请从讨论重新打开。", readLoading: false });
      return;
    }
    const app = getApp();
    if (app && app.globalData && app.globalData.useFixture) {
      this.setData({ profile: null, state: "error", message: "离线演示未提供个人资料，请连接网站后重试。", readLoading: false });
      return;
    }
    const result = await request(`/api/v1/users/${encodeURIComponent(this.handle)}`);
    if (!this.acceptRead(ticket)) return;
    const profile = result.ok ? profileView(result.body, this.handle) : null;
    this.setData({ profile, state: profile ? "ready" : "error", readLoading: false,
      message: profile ? "" : ((result.error && result.error.message) || "公开资料暂时无法读取，请稍后重试。") });
  },
  openContribution(event) {
    if (!this.readVisible || this.data.readLoading || this.data.state !== "ready") return;
    const id = Number(event.currentTarget.dataset.id);
    if (!Number.isSafeInteger(id) || id <= 0 || !this.data.profile.contributions.some((item) => item.topicId === id)) return;
    wx.navigateTo({ url: `/pages/discussion/detail?topicId=${id}&postNumber=1` });
  },
  back() {
    if (getCurrentPages().length > 1) wx.navigateBack({ delta: 1 });
    else wx.switchTab({ url: "/pages/news/index" });
  }
});
