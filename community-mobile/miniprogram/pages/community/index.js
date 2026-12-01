const { demo } = require("../../utils/logic");
const { origin, request } = require("../../utils/net");
const { readLifecycle } = require("../../utils/read_lifecycle");

function fixtureMode() {
  const app = getApp();
  return Boolean(app && app.globalData && app.globalData.useFixture);
}

const blank = { groups: [], state: "loading", message: "" };
const changed = { groups: [], state: "error", message: "数据来源已变化，请刷新专题。" };
const validSlug = slug => typeof slug === "string" && /^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$/.test(slug);
function validGroups(groups) {
  if (!Array.isArray(groups)) return false;
  const seen = new Set();
  return groups.every(group => group && typeof group.name === "string" && group.name.trim().length > 0 &&
    !seen.has(group.name) && seen.add(group.name) && Array.isArray(group.communities) &&
    group.communities.every(item => item && typeof item.name === "string" && item.name.length > 0 && validSlug(item.slug)));
}

Page({
  data: { ...blank },
  ...readLifecycle(blank, changed),
  onLoad() {
    this.initRead();
    this.collapsedGroups = new Set();
    this.foldSource = null;
    return this.reload();
  },
  async reload() {
    const ticket = this.beginRead();
    const result = ticket.fixture ? { ok: true, body: demo.communities } : await request("/api/v1/communities");
    if (!this.acceptRead(ticket)) return;
    if (!result.ok || !result.body || !validGroups(result.body.groups)) {
      this.setData({ groups: [], state: "error", message: (result.error && result.error.message) || "专题暂时不能读取。", readLoading: false });
      return;
    }
    const source = JSON.stringify([ticket.server, ticket.fixture]);
    if (source !== this.foldSource) {
      this.collapsedGroups.clear();
      this.foldSource = source;
    }
    const groups = result.body.groups.filter(group => group.communities.length)
      .map(group => ({ ...group, expanded: !this.collapsedGroups.has(group.name) }));
    this.loadedServer = ticket.server;
    this.loadedFixture = ticket.fixture;
    this.setData({ groups, state: groups.length ? "ok" : "empty", message: "", readLoading: false });
  },
  current() {
    if (!this.readVisible || this.data.readLoading || this.data.state !== "ok") return;
    if (origin() !== this.loadedServer || fixtureMode() !== this.loadedFixture) {
      this.readEpoch++;
      this.setData({ ...changed, readLoading: false });
      return false;
    }
    return true;
  },
  toggleGroup(event) {
    if (!this.current()) return;
    const name = event.currentTarget.dataset.name;
    if (typeof name !== "string" || !this.data.groups.some(group => group.name === name)) return;
    if (this.collapsedGroups.has(name)) this.collapsedGroups.delete(name);
    else this.collapsedGroups.add(name);
    this.setData({ groups: this.data.groups.map(group => ({ ...group, expanded: !this.collapsedGroups.has(group.name) })) });
  },
  open(event) {
    if (!this.current()) return;
    const slug = event.currentTarget.dataset.slug;
    if (!validSlug(slug) || !this.data.groups.some(group => group.expanded && group.communities.some(item => item.slug === slug))) return;
    wx.navigateTo({ url: `/pages/community/detail?slug=${encodeURIComponent(slug)}` });
  }
});
