(() => {
  const prefix = 'community:recent:v1:';
  const validId = value => Number.isSafeInteger(value) && value > 0;
  const keyFor = owner => prefix + owner;
  function read(owner) {
    try {
      const value = JSON.parse(sessionStorage.getItem(keyFor(owner)) || '[]');
      if (!Array.isArray(value)) return [];
      return value.filter(item => item && validId(item.topicId) && validId(item.postNumber) &&
        Number.isSafeInteger(item.viewedAt) && item.viewedAt > 0).slice(0, 50)
        .map(({topicId, postNumber, viewedAt}) => ({topicId, postNumber, viewedAt}));
    } catch (_) { return null; }
  }
  function write(owner, items) {
    try { sessionStorage.setItem(keyFor(owner), JSON.stringify(items)); return true; }
    catch (_) { return false; }
  }

  const discussion = document.querySelector('[data-recent-topic]');
  if (discussion && discussion.dataset.recentOwner) {
    const owner = discussion.dataset.recentOwner;
    const topicId = Number(discussion.dataset.recentTopic);
    const postNumber = Number(discussion.dataset.recentFloor);
    function remember(number) {
      if (!validId(topicId) || !validId(number)) return;
      const previous = (read(owner) || []).filter(item => item.topicId !== topicId);
      write(owner, [{topicId, postNumber: number, viewedAt: Date.now()}, ...previous].slice(0, 50));
    }
    remember(postNumber);
    let userScrolled = false, scrollTimer;
    const enableScrollTracking = () => { userScrolled = true; };
    ['wheel', 'touchmove', 'pointerdown'].forEach(name => document.addEventListener(name, enableScrollTracking, {passive: true}));
    document.addEventListener('keydown', event => {
      if (['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '].includes(event.key)) userScrolled = true;
    });
    window.addEventListener('scroll', () => {
      if (!userScrolled) return;
      clearTimeout(scrollTimer);
      scrollTimer = setTimeout(() => {
        const target = Math.min(window.innerHeight * .35, 200);
        const visible = Array.from(discussion.querySelectorAll('.floor[id^="post-"]')).map(element => ({element, rect: element.getBoundingClientRect()}))
          .filter(item => item.rect.bottom > 0 && item.rect.top < window.innerHeight)
          .sort((a, b) => Math.abs(Math.max(0, a.rect.top) - target) - Math.abs(Math.max(0, b.rect.top) - target));
        if (!visible.length) return;
        const match = /^post-([1-9]\d*)$/.exec(visible[0].element.id);
        if (match) remember(Number(match[1]));
      }, 500);
    }, {passive: true});
  }

  const box = document.querySelector('[data-recent-reading]');
  if (!box || !box.dataset.owner) return;
  const owner = box.dataset.owner;
  const list = box.querySelector('[data-recent-list]');
  const status = box.querySelector('[data-recent-status]');
  const clear = box.querySelector('[data-recent-clear]');
  const retry = box.querySelector('[data-recent-retry]');
  let sequence = 0;
  let pending;

  async function refresh() {
    const current = ++sequence;
    if (pending) pending.abort();
    list.replaceChildren();
    clear.hidden = true;
    retry.hidden = true;
    const entries = read(owner);
    if (!entries) { status.textContent = '浏览器会话存储不可用，无法显示最近阅读。'; return; }
    if (!entries.length) { status.textContent = '当前会话还没有阅读记录。'; return; }
    clear.hidden = false;
    pending = new AbortController();
    status.textContent = '正在核对可见内容…';
    try {
      const response = await fetch('/api/v1/me/recent-reading/resolve', {
        method: 'POST', credentials: 'same-origin', cache: 'no-store', signal: pending.signal,
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({items: entries.map(({topicId, postNumber}) => ({topicId, postNumber}))}),
      });
      if (current !== sequence) return;
      if (response.status === 401) { clear.hidden = true; status.textContent = '登录已失效，请重新登录后查看。'; return; }
      if (!response.ok) throw new Error('resolve');
      const data = await response.json();
      if (current !== sequence) return;
      if (data.handle !== owner) { clear.hidden = true; status.textContent = '账号已变化，请刷新页面。'; return; }
      if (!Array.isArray(data.items)) throw new Error('invalid response');
      const visible = new Map(data.items.map(item => [`${item.topicId}:${item.postNumber}`, item]));
      for (const entry of entries) {
        const item = visible.get(`${entry.topicId}:${entry.postNumber}`);
        const expected = `/discussions/${entry.topicId}?postNumber=${entry.postNumber}#post-${entry.postNumber}`;
        if (!item || typeof item.title !== 'string' || item.href !== expected) continue;
        const row = document.createElement('li');
        const link = document.createElement('a');
        link.href = expected;
        link.textContent = item.title;
        const meta = document.createElement('span');
        meta.className = 'meta';
        meta.textContent = `第 ${entry.postNumber} 楼 · ${new Date(entry.viewedAt).toLocaleString('zh-CN')}`;
        row.append(link, meta);
        list.append(row);
      }
      status.textContent = list.children.length ? '' : '当前记录没有可见的公开楼层。';
      clear.hidden = false;
    } catch (error) {
      if (current === sequence && error.name !== 'AbortError') {
        status.textContent = '暂时无法核对记录，请稍后重试。';
        retry.hidden = false;
      }
    } finally {
      if (current === sequence) pending = null;
    }
  }

  retry.addEventListener('click', () => {
    status.focus();
    void refresh();
  });
  clear.addEventListener('click', () => {
    if (write(owner, [])) refresh();
    else status.textContent = '无法清除本页会话记录，请检查浏览器存储设置。';
  });
  window.addEventListener('pagehide', () => { list.hidden = true; });
  window.addEventListener('pageshow', event => {
    if (event.persisted) { list.hidden = false; void refresh(); }
  });
  window.addEventListener('focus', () => { void refresh(); });
  window.addEventListener('storage', event => {
    if (event.key === 'community-notification-change') void refresh();
  });
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') void refresh();
  });
  void refresh();
})();
