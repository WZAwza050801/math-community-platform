const { demo } = require("../../utils/logic");
const { origin, request } = require("../../utils/net");
const { searchView } = require("../../utils/read_model");
const { readLifecycle } = require("../../utils/read_lifecycle");

function fixtureMode() {
  const app = getApp();
  return Boolean(app && app.globalData && app.globalData.useFixture);
}

function newsSlug(item) {
  if (typeof item.slug === "string" && item.slug && item.slug !== "." && item.slug !== ".." && !/[\/?#]/.test(item.slug)) return item.slug;
  const match = typeof item.publicUrl === "string" && /\/news\/([^/?#]+)$/.exec(item.publicUrl);
  if (!match) return "";
  try {
    const slug = decodeURIComponent(match[1]);
    return slug && slug !== "." && slug !== ".." && !/[\/?#]/.test(slug) ? slug : "";
  } catch (_) { return ""; }
}

const scopes = ["all", "problem", "news", "discussion"];
function searchPath(query, scope, cursor) {
  let path = "/api/v1/search?q=" + encodeURIComponent(query);
  if (scope !== "all") path += "&scope=" + encodeURIComponent(scope);
  if (cursor) path += "&cursor=" + encodeURIComponent(cursor);
  return path;
}
function validResponse(body, query, scope) {
  return body && Array.isArray(body.items) &&
    (body.query === undefined || body.query === query) &&
    (body.scope === undefined ? scope === "all" : body.scope === scope) &&
    (scope === "all" || body.items.every(item => item && item.kind === scope));
}
function itemKey(item) {
  return item && typeof item.kind === "string" && (typeof item.id === "string" || Number.isSafeInteger(item.id))
    ? JSON.stringify([item.kind, String(item.id)]) : "";
}
function displayItems(items) {
  return items.map(item => ({ ...item, _searchKey: itemKey(item) }));
}

Page({
  data: { items: [], query: "", scope: "all", nextCursor: null, state: "empty", message: "请输入要查找的内容。" },
  ...readLifecycle(
    { items: [], nextCursor: null, state: "loading", message: "正在搜索…" },
    { items: [], nextCursor: null, state: "error", message: "数据来源已变化，请重新搜索。" }
  ),
  onLoad(options = {}) {
    this.initRead();
    this.hasSearched = false;
    this.pagesLoaded = 0;
    this.returnPosition = null;
    const scope = scopes.includes(options.scope) ? options.scope : "all";
    this.setData({ scope });
    if (fixtureMode()) {
      this.hasSearched = true;
      this.pagesLoaded = 1;
      this.loadedServer = origin();
      this.loadedFixture = true;
      const items = demo.searchShulun.items.filter(item => scope === "all" || item.kind === scope);
      this.setData(searchView({ ...demo.searchShulun, items: displayItems(items) }, demo.searchShulun.query));
    }
  },
  reload() {
    if (this.hasSearched) return this.runSearch(this.returnPosition);
  },
  edit(event) {
    this.readEpoch++;
    this.hasSearched = false;
    this.returnPosition = null;
    this.setData({ query: event.detail.value, items: [], nextCursor: null, state: "empty", message: "输入已变化，请重新搜索。", readLoading: false });
  },
  setScope(event) {
    const scope = event.currentTarget.dataset.scope;
    if (!this.readVisible || !scopes.includes(scope) || scope === this.data.scope) return;
    this.readEpoch++;
    this.returnPosition = null;
    this.setData({ scope, items: [], nextCursor: null, readLoading: false });
    if (this.hasSearched) return this.submit();
  },
  submit() {
    this.returnPosition = null;
    return this.runSearch(null);
  },
  async runSearch(position) {
    const query = String(this.data.query || "").trim();
    const scope = this.data.scope;
    if (!query) {
      this.readEpoch++;
      this.hasSearched = false;
      this.setData({ ...searchView(null, ""), readLoading: false });
      return;
    }
    this.hasSearched = true;
    const ticket = this.beginRead();
    if (!position || position.query !== query || position.scope !== scope ||
        position.server !== ticket.server || position.fixture !== ticket.fixture) position = null;
    if (fixtureMode()) {
      const fixture = query === demo.searchShulun.query ? demo.searchShulun.items : [];
      const items = fixture.filter(item => scope === "all" || item.kind === scope);
      this.pagesLoaded = 1;
      this.loadedServer = ticket.server;
      this.loadedFixture = ticket.fixture;
      this.showResults({ items, nextCursor: null }, query, position, ticket);
      return;
    }
    const result = await request(searchPath(query, scope));
    if (!this.acceptRead(ticket)) return;
    if (!result.ok || !validResponse(result.body, query, scope)) {
      this.setData({ ...searchView(null, query, (result.error && result.error.message) || "搜索暂时不能使用。"), readLoading: false });
      return;
    }
    const items = result.body.items.slice();
    let cursor = typeof result.body.nextCursor === "string" ? result.body.nextCursor : null;
    let pages = 1;
    let recoveryError = "";
    const seen = new Set(items.map(itemKey));
    while (position && !items.some(item => itemKey(item) === position.key) && cursor && pages < position.pages) {
      const next = await request(searchPath(query, scope, cursor));
      if (!this.acceptRead(ticket)) return;
      if (!next.ok || !validResponse(next.body, query, scope)) {
        if (next.status === 409 && next.error && next.error.code === "snapshot_expired") {
          cursor = null;
          recoveryError = "搜索结果已变化，请重新搜索。";
        } else recoveryError = "暂时无法恢复上次阅读位置，请继续加载或重新搜索。";
        break;
      }
      for (const item of next.body.items) {
        const key = itemKey(item);
        if (!seen.has(key)) { seen.add(key); items.push(item); }
      }
      pages++;
      const nextCursor = typeof next.body.nextCursor === "string" ? next.body.nextCursor : null;
      if (nextCursor === cursor) { cursor = null; recoveryError = "分页状态已变化，请重新搜索。"; break; }
      cursor = nextCursor;
    }
    this.pagesLoaded = pages;
    this.loadedServer = ticket.server;
    this.loadedFixture = ticket.fixture;
    this.showResults({ items, nextCursor: cursor }, query, position, ticket, recoveryError);
  },
  showResults(body, query, position, ticket, recoveryError = "") {
    const index = position ? body.items.findIndex(item => itemKey(item) === position.key) : -1;
    const view = searchView(body, query);
    view.items = displayItems(view.items);
    if (recoveryError) view.message = recoveryError;
    else if (position && index < 0) view.message = "上次阅读位置已变化，已显示最新结果。";
    this.returnPosition = null;
    this.setData({ ...view, readLoading: false }, () => {
      if (index >= 0 && this.acceptRead(ticket) && typeof wx.pageScrollTo === "function") {
        wx.pageScrollTo({ selector: `#search-row-${index}`, duration: 0 });
      }
    });
  },
  async loadMore() {
    const cursor = this.data.nextCursor;
    const query = String(this.data.query || "").trim();
    const scope = this.data.scope;
    if (!cursor || !query || this.data.readLoading || !this.hasSearched || fixtureMode()) return;
    const previous = this.data.items;
    const ticket = this.beginRead();
    this.setData({ items: previous, nextCursor: cursor, state: "loadingMore", message: "正在加载…" });
    const result = await request(searchPath(query, scope, cursor));
    if (!this.acceptRead(ticket)) return;
    if (!result.ok || !validResponse(result.body, query, scope)) {
      const expired = result.status === 409 && result.error && result.error.code === "snapshot_expired";
      this.setData({ items: previous, nextCursor: expired ? null : cursor, state: "ok",
        message: expired ? "搜索结果已变化，请重新搜索。" : (result.error && result.error.message) || "加载失败，请重试。", readLoading: false });
      return;
    }
    const incoming = Array.isArray(result.body.items) ? result.body.items : [];
    const seen = new Set(previous.map((item) => `${item.kind}:${item.id}`));
    const items = previous.slice();
    for (const item of incoming) {
      const key = `${item.kind}:${item.id}`;
      if (!seen.has(key)) { seen.add(key); items.push(item); }
    }
    const next = typeof result.body.nextCursor === "string" ? result.body.nextCursor : null;
    this.pagesLoaded++;
    this.setData({ items: displayItems(items), nextCursor: next === cursor ? null : next, state: items.length ? "ok" : "empty",
      message: next === cursor ? "分页状态已变化，请重新搜索。" : items.length ? "" : next ? "本页没有公开结果，可继续加载。" : "没有找到公开内容。", readLoading: false });
  },
  open(event) {
    const index = Number(event.currentTarget.dataset.index);
    const item = Number.isInteger(index) && index >= 0 ? this.data.items[index] : null;
    if (!item || !this.readVisible || this.data.readLoading || origin() !== this.loadedServer || fixtureMode() !== this.loadedFixture) return;
    let url = "";
    if (item.kind === "problem" && typeof item.id === "string" && /^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$/.test(item.id)) {
      url = `/pages/problems/detail?uid=${encodeURIComponent(item.id)}`;
    } else if (item.kind === "discussion" && /^\d+$/.test(String(item.id))) {
      const id = Number(item.id);
      if (Number.isSafeInteger(id) && id > 0) url = `/pages/discussion/detail?topicId=${id}&postNumber=1`;
    } else if (item.kind === "news") {
      const slug = newsSlug(item);
      if (slug) url = `/pages/news/detail?slug=${encodeURIComponent(slug)}`;
    }
    if (!url) return;
    const items = this.data.items;
    const epoch = this.readEpoch;
    const navigate = key => {
      if (!this.readVisible || this.readEpoch !== epoch || this.data.items !== items ||
          origin() !== this.loadedServer || fixtureMode() !== this.loadedFixture) return;
      this.returnPosition = { key, query: String(this.data.query || "").trim(), scope: this.data.scope,
        server: this.loadedServer, fixture: this.loadedFixture, pages: Math.max(1, this.pagesLoaded) };
      wx.navigateTo({ url });
    };
    if (typeof wx.createSelectorQuery !== "function") return navigate(itemKey(item));
    let finished = false;
    const finish = key => {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      navigate(key);
    };
    const timer = setTimeout(() => finish(itemKey(item)), 250);
    try {
      wx.createSelectorQuery().in(this).selectAll(".search-result").boundingClientRect().exec(result => {
        const rects = result && result[0];
        const first = Array.isArray(rects) && rects.find(rect => rect && rect.bottom > 0 && rect.dataset);
        const visible = first && items[Number(first.dataset.index)];
        finish(itemKey(visible) || itemKey(item));
      });
    } catch (_) { finish(itemKey(item)); }
  }
});
