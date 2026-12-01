const { demo } = require('../../utils/logic');
const { origin, request } = require('../../utils/net');
const { readLifecycle } = require('../../utils/read_lifecycle');
const { topicKindLabel } = require('../../utils/read_model');

function fixtureMode() {
  const app = getApp();
  return Boolean(app && app.globalData && app.globalData.useFixture);
}

const blank = { name: '', description: '', pinned: [], items: [], nextCursor: null,
  state: 'loading', message: '', loadingMore: false, moreError: '' };
const changed = { ...blank, state: 'error', message: '数据来源已变化，请刷新专题。' };
const validSlug = slug => typeof slug === 'string' && /^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$/.test(slug);
const validTopic = (topic, slug) => topic && Number.isSafeInteger(topic.id) && topic.id > 0 &&
  typeof topic.title === 'string' && topic.title.length > 0 && topic.communitySlug === slug;

function validPage(body, slug, sort) {
  return body && body.slug === slug && typeof body.name === 'string' && body.name.length > 0 &&
    body.sort === sort && ['ok', 'unavailable'].includes(body.topicsState) && Array.isArray(body.pinned) && Array.isArray(body.items) &&
    body.pinned.every(topic => validTopic(topic, slug)) && body.items.every(topic => validTopic(topic, slug)) &&
    (body.nextCursor === null || (typeof body.nextCursor === 'string' && body.nextCursor.length > 0));
}

function communityPath(slug, sort, cursor) {
  const query = [];
  if (sort === 'new') query.push('sort=new');
  if (cursor) query.push(`cursor=${encodeURIComponent(cursor)}`);
  return `/api/v1/communities/${encodeURIComponent(slug)}${query.length ? `?${query.join('&')}` : ''}`;
}

function fixtureCommunity(slug, sort) {
  const community = demo.communities.groups.flatMap(group => group.communities).find(item => item.slug === slug);
  if (!community) return null;
  const field = sort === 'new' ? 'publishedAt' : 'lastPublicActivityAt';
  const items = demo.home.topTopics.filter(topic => topic.communitySlug === slug).slice();
  items.sort((a, b) => {
    const left = typeof a[field] === 'string' ? a[field] : '';
    const right = typeof b[field] === 'string' ? b[field] : '';
    return left === right ? a.id - b.id : left < right ? 1 : -1;
  });
  return { ...community, topicsState: 'ok', sort, pinned: [], items, nextCursor: null };
}

function uniqueTopics(items, seen = new Set()) {
  return items.filter(item => !seen.has(item.id) && seen.add(item.id))
    .map(item => ({ ...item, topicKindLabel: topicKindLabel(item.topicKind) }));
}
function unavailable(result) {
  return [403, 404, 503].includes(result.status) ||
    (result.status === 409 && result.error && result.error.code === 'snapshot_expired') ||
    (result.ok && result.body && result.body.topicsState === 'unavailable');
}

Page({
  data: { ...blank, sort: 'activity', canSort: false },
  ...readLifecycle(blank, changed),
  onLoad(query) {
    this.initRead();
    this.pagesLoaded = 0;
    this.returnPosition = null;
    this.slug = typeof query.slug === 'string' ? query.slug : '';
    this.setData({ sort: 'activity', canSort: validSlug(this.slug) });
    return this.reload();
  },
  setSort(event) {
    const sort = event.currentTarget.dataset.sort;
    if (!this.readVisible || !['activity', 'new'].includes(sort) || sort === this.data.sort) return;
    this.returnPosition = null;
    this.setData({ sort });
    return this.reload();
  },
  async reload() {
    let position = this.returnPosition;
    this.returnPosition = null;
    const ticket = this.beginRead();
    const sort = this.data.sort;
    if (!position || position.slug !== this.slug || position.sort !== sort ||
        position.server !== ticket.server || position.fixture !== ticket.fixture) position = null;
    if (!validSlug(this.slug)) {
      this.setData({ ...changed, message: '专题链接不完整，请返回专题目录。', readLoading: false });
      return;
    }
    const result = ticket.fixture
      ? { ok: true, body: fixtureCommunity(this.slug, sort) }
      : await request(communityPath(this.slug, sort));
    if (!this.acceptRead(ticket)) return;
    const body = result.body;
    if (!result.ok || !validPage(body, this.slug, sort) || body.topicsState !== 'ok') {
      this.setData({ ...changed, message: (result.error && result.error.message) || '专题讨论暂时不能读取，请稍后重试。', readLoading: false });
      return;
    }
    let seen = new Set();
    let pinned = uniqueTopics(body.pinned, seen);
    let items = uniqueTopics(body.items, seen);
    let nextCursor = body.nextCursor;
    let pages = 1;
    let moreError = '';
    while (position && ![...pinned, ...items].some(item => item.id === position.id) && nextCursor && pages < position.pages) {
      const next = await request(communityPath(this.slug, sort, nextCursor));
      if (!this.acceptRead(ticket)) return;
      if (!next.ok || !validPage(next.body, this.slug, sort) || next.body.topicsState !== 'ok') {
        if (unavailable(next)) {
          this.setData({ ...changed, message: '专题讨论已变化或暂时不可用，请刷新。', readLoading: false });
          return;
        }
        moreError = '暂时无法恢复上次阅读位置，请继续加载或刷新。';
        break;
      }
      seen = new Set();
      pinned = uniqueTopics(next.body.pinned, seen);
      items = uniqueTopics(items, seen).concat(uniqueTopics(next.body.items, seen));
      pages++;
      if (next.body.nextCursor === nextCursor) { nextCursor = null; moreError = '专题分页异常，请刷新。'; break; }
      nextCursor = next.body.nextCursor;
    }
    const foundPosition = position && [...pinned, ...items].some(item => item.id === position.id);
    if (position && !foundPosition && !moreError) moreError = '上次阅读位置已变化，已显示最新讨论。';
    this.pagesLoaded = pages;
    this.loadedServer = ticket.server;
    this.loadedFixture = ticket.fixture;
    this.setData({ name: body.name, description: typeof body.description === 'string' ? body.description : '',
      pinned, items, nextCursor, state: pinned.length || items.length || nextCursor ? 'ok' : 'empty',
      message: '', loadingMore: false, moreError, readLoading: false }, () => {
      if (foundPosition && this.acceptRead(ticket) && typeof wx.pageScrollTo === 'function') {
        wx.pageScrollTo({ selector: `#community-topic-${position.id}`, duration: 0 });
      }
    });
  },
  current() {
    if (!this.readVisible || this.data.readLoading || !['ok', 'empty'].includes(this.data.state)) return false;
    if (origin() !== this.loadedServer || fixtureMode() !== this.loadedFixture) {
      this.readEpoch++;
      this.setData({ ...changed, readLoading: false });
      return false;
    }
    return true;
  },
  onReachBottom() { return this.loadMore(); },
  async loadMore() {
    const cursor = this.data.nextCursor;
    if (!this.current() || this.loadedFixture || !cursor || this.data.loadingMore) return;
    const ticket = { epoch: this.readEpoch, server: this.loadedServer, fixture: false };
    const sort = this.data.sort;
    this.setData({ loadingMore: true, moreError: '' });
    const result = await request(communityPath(this.slug, sort, cursor));
    if (!this.acceptRead(ticket)) return;
    if (!result.ok || !validPage(result.body, this.slug, sort) || result.body.topicsState !== 'ok') {
      if (unavailable(result)) {
        this.setData({ ...changed, message: '专题讨论已变化或暂时不可用，请刷新。', readLoading: false });
      } else {
        this.setData({ loadingMore: false, moreError: (result.error && result.error.message) || '加载更多失败，请重试。' });
      }
      return;
    }
    const seen = new Set();
    const pinned = uniqueTopics(result.body.pinned, seen);
    const retained = uniqueTopics(this.data.items, seen);
    const additional = uniqueTopics(result.body.items, seen);
    const items = retained.concat(additional);
    const repeated = result.body.nextCursor === cursor;
    const nextCursor = repeated ? null : result.body.nextCursor;
    this.pagesLoaded++;
    this.setData({ pinned, items, loadingMore: false, nextCursor,
      state: pinned.length || items.length || nextCursor ? 'ok' : 'empty',
      moreError: repeated ? '专题分页异常，请刷新。' : '' });
  },
  back() { wx.navigateBack({ delta: 1 }); },
  compose() {
    if (!this.current()) return;
    wx.navigateTo({ url: `/pages/composer/index?mode=proof&communityId=${encodeURIComponent(this.slug)}` });
  },
  openTopic(event) {
    if (!this.current()) return;
    const id = Number(event.currentTarget.dataset.id);
    if (!Number.isSafeInteger(id) || id < 1 || ![...this.data.pinned, ...this.data.items].some(item => item.id === id)) return;
    const epoch = this.readEpoch;
    const sort = this.data.sort;
    const navigate = visibleId => {
      if (this.readEpoch !== epoch || !this.current() || this.data.sort !== sort ||
          ![...this.data.pinned, ...this.data.items].some(item => item.id === id)) return;
      const current = [...this.data.pinned, ...this.data.items];
      this.returnPosition = { id: current.some(item => item.id === visibleId) ? visibleId : id,
        slug: this.slug, sort, server: this.loadedServer, fixture: this.loadedFixture, pages: Math.max(1, this.pagesLoaded) };
      wx.navigateTo({ url: `/pages/discussion/detail?topicId=${id}&postNumber=1` });
    };
    if (typeof wx.createSelectorQuery !== 'function') return navigate(id);
    let finished = false;
    const finish = visibleId => {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      navigate(visibleId);
    };
    const timer = setTimeout(() => finish(id), 250);
    try {
      wx.createSelectorQuery().in(this).selectAll('.community-topic').boundingClientRect().exec(result => {
        const rects = result && result[0];
        const first = Array.isArray(rects) && rects.find(rect => rect && rect.bottom > 0 && rect.dataset);
        const visibleId = first ? Number(first.dataset.id) : id;
        finish(Number.isSafeInteger(visibleId) && visibleId > 0 ? visibleId : id);
      });
    } catch (_) { finish(id); }
  }
});
