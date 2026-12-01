const { loginSession } = require("../../utils/client");
const { loadSession, saveSession, request, origin } = require("../../utils/net");

Page({
  data: { email: "", password: "", message: "", next: "" },
  onLoad(query) {
    this.setData({ next: query.next || "" });
  },
  edit(event) {
    this.authEpoch = (this.authEpoch || 0) + 1;
    this.setData({ [event.currentTarget.dataset.field]: event.detail.value });
  },
  onHide() {
    this.authEpoch = (this.authEpoch || 0) + 1;
  },
  onUnload() {
    this.authEpoch = (this.authEpoch || 0) + 1;
  },
  async submit() {
    const session = loadSession();
    const server = origin();
    const epoch = this.authEpoch = (this.authEpoch || 0) + 1;
    const result = await request("/api/v1/auth/login", {
      method: "POST",
      json: { email: this.data.email, password: this.data.password }
    });
    const current = loadSession();
    if (this.authEpoch !== epoch || origin() !== server ||
        current.token !== session.token || current.generation !== session.generation ||
        (current.user && current.user.forumUserId) !== (session.user && session.user.forumUserId)) return;
    if (!result.ok) {
      this.setData({ message: (result.error && result.error.message) || "登录没有完成。" });
      return;
    }
    const next = loginSession(current, result.body, server);
    if (next === current) {
      this.setData({ message: "登录未完成，请稍后重试。" });
      return;
    }
    saveSession(next);
    if (this.data.next) {
      wx.redirectTo({ url: decodeURIComponent(this.data.next) });
      return;
    }
    wx.switchTab({ url: "/pages/me/index" });
  },
  goRegister() {
    wx.navigateTo({ url: "/pages/auth/register" });
  },
  goVerify() {
    wx.navigateTo({ url: "/pages/auth/verify" });
  },
  cancel() {
    wx.navigateBack({ delta: 1 });
  }
});
