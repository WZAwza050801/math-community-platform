const { demo } = require("../../utils/logic");
const { origin, request } = require("../../utils/net");
const { problemMathBlocks } = require("../../utils/problem_math");

function displayProblem(item) {
  return { ...item, titleBlocks: problemMathBlocks(item.title) };
}

function fixtureMode() {
  const app = getApp();
  return Boolean(app && app.globalData && app.globalData.useFixture);
}

function validPage(body) {
  return body && Array.isArray(body.items) &&
    body.items.every((item) => item && typeof item.problemUid === "string" && item.problemUid.length > 0 && typeof item.title === "string") &&
    (body.nextCursor === null || (typeof body.nextCursor === "string" && body.nextCursor.length > 0));
}

Page({
  data: { items: [], state: "loading", message: "", nextCursor: null, loadingMore: false, moreError: "" },
  onLoad() {
    this.active = true;
    this.epoch = 0;
    return this.reload();
  },
  onUnload() {
    this.active = false;
    this.epoch++;
  },
  onReachBottom() {
    return this.loadMore();
  },
  current(epoch, server) {
    if (!this.active || epoch !== this.epoch) return false;
    if (origin() !== server || fixtureMode()) {
      this.epoch++;
      this.setData({ items: [], nextCursor: null, loadingMore: false, moreError: "", state: "error", message: "数据来源已变化，请刷新列表。" });
      return false;
    }
    return true;
  },
  async reload() {
    const epoch = ++this.epoch;
    if (fixtureMode()) {
      this.setData({
        items: [
          { problemUid: "Q-A", title: demo.problemQA.title },
          { problemUid: "Q-B", title: "Q-A 的特例" }
        ],
        state: "ok", message: "", nextCursor: null, loadingMore: false, moreError: ""
      });
      return;
    }
    const server = origin();
    this.setData({ items: [], state: "loading", message: "", nextCursor: null, loadingMore: false, moreError: "" });
    const result = await request("/api/v1/problems");
    if (!this.current(epoch, server)) return;
    if (!result.ok || !validPage(result.body)) {
      this.setData({ state: "error", message: (result.error && result.error.message) || "问题列表暂时不能读取。" });
      return;
    }
    const seen = new Set();
    const items = result.body.items.filter((item) => !seen.has(item.problemUid) && seen.add(item.problemUid)).map(displayProblem);
    this.loadedServer = server;
    this.setData({ items, state: items.length ? "ok" : "empty", nextCursor: result.body.nextCursor, message: "" });
  },
  async loadMore() {
    const cursor = this.data.nextCursor;
    if (!this.active || this.data.state !== "ok" || this.data.loadingMore || !cursor) return;
    if (!this.current(this.epoch, this.loadedServer)) return;
    const epoch = this.epoch;
    const server = origin();
    this.setData({ loadingMore: true, moreError: "" });
    const result = await request(`/api/v1/problems?cursor=${encodeURIComponent(cursor)}`);
    if (!this.current(epoch, server)) return;
    if (!result.ok) {
      if (result.status === 409 && result.error && result.error.code === "snapshot_expired") {
        this.setData({ items: [], state: "error", message: "问题列表已变化，请刷新。", nextCursor: null, loadingMore: false });
      } else {
        this.setData({ loadingMore: false, moreError: (result.error && result.error.message) || "加载更多失败，请重试。" });
      }
      return;
    }
    if (!validPage(result.body)) {
      this.setData({ loadingMore: false, moreError: "问题列表数据无法识别，请重试。" });
      return;
    }
    const seen = new Set(this.data.items.map((item) => item.problemUid));
    const additional = result.body.items.filter((item) => !seen.has(item.problemUid) && seen.add(item.problemUid)).map(displayProblem);
    const repeated = result.body.nextCursor === cursor;
    this.setData({
      items: this.data.items.concat(additional), loadingMore: false,
      nextCursor: repeated ? null : result.body.nextCursor,
      moreError: repeated ? "问题列表分页异常，请刷新。" : ""
    });
  },
  open(event) {
    const uid = event.currentTarget.dataset.uid;
    if (typeof uid !== "string" || !uid) return;
    wx.navigateTo({ url: `/pages/problems/detail?uid=${encodeURIComponent(uid)}` });
  }
});
