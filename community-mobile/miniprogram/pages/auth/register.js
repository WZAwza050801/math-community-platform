const { request } = require("../../utils/net");

Page({
  data: { email: "", handle: "", nickname: "", password: "", message: "" },
  edit(event) {
    this.setData({ [event.currentTarget.dataset.field]: event.detail.value });
  },
  async submit() {
    const result = await request("/api/v1/auth/register", {
      method: "POST",
      json: {
        email: this.data.email,
        handle: this.data.handle,
        nickname: this.data.nickname,
        password: this.data.password
      }
    });
    if (!result.ok) {
      this.setData({ message: (result.error && result.error.message) || "注册没有完成。" });
      return;
    }
    wx.redirectTo({ url: `/pages/auth/verify?email=${encodeURIComponent(this.data.email)}` });
  }
});
