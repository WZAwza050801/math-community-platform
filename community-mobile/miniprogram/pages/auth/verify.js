const { request } = require("../../utils/net");

Page({
  data: { token: "", message: "", ok: false, items: [] },
  onLoad(query) {
    this.email = query.email ? decodeURIComponent(query.email) : "";
  },
  edit(event) {
    this.setData({ [event.currentTarget.dataset.field]: event.detail.value });
  },
  async loadMailbox() {
    const result = await request("/api/v1/demo/mailbox");
    if (!result.ok) {
      this.setData({ ok: false, message: (result.error && result.error.message) || "收件箱不可用。" });
      return;
    }
    const items = (result.body.items || []).filter((item) => item.purpose === "verify" && !item.consumed);
    const mine = this.email ? items.filter((item) => item.email === this.email) : items;
    this.setData({ items: mine, ok: true, message: mine.length ? "请点选一封验证信。" : "没有未使用的验证信。" });
  },
  useToken(event) {
    this.setData({ token: event.currentTarget.dataset.token });
  },
  async submit() {
    const result = await request("/api/v1/auth/verify", {
      method: "POST",
      json: { token: this.data.token }
    });
    if (!result.ok) {
      this.setData({ ok: false, message: (result.error && result.error.message) || "验证没有完成。" });
      return;
    }
    this.setData({ ok: true, message: "邮箱已验证。可以返回登录。" });
  }
});
