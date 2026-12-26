(() => {
  const paper = document.querySelector('[data-reading-owner]');
  const box = document.querySelector('[data-resume-paper]');
  const owner = paper?.dataset.readingOwner || box?.closest('[data-private-owner]')?.dataset.privateOwner;
  if (!owner) return;
  const key = 'mathesis:paper:v1:' + owner;
  if (paper) {
    const entry = {ref: paper.elements.paperRef.value, uid: paper.elements.problemUid.value};
    try { sessionStorage.setItem(key, JSON.stringify(entry)); } catch (_) {}
    return;
  }
  let sequence = 0;
  async function resume() {
    const attempt = ++sequence;
    box.hidden = true;
    try {
      const {ref, uid} = JSON.parse(sessionStorage.getItem(key) || '{}');
      if (!ref || !uid || !/^[A-Za-z0-9_-]{1,200}$/.test(ref) || !/^[A-Za-z0-9_-]{1,80}$/.test(uid)) return;
      const response = await fetch('/api/v1/me/bookmarks/recent-paper?' + new URLSearchParams({ref, uid}),
        {cache: 'no-store', credentials: 'same-origin', redirect: 'error'});
      if (!response.ok) return;
      const result = await response.json();
      if (attempt !== sequence || result.owner !== owner) return;
      box.querySelector('p').textContent = '上次打开「' + result.topic + '」的原文对照' +
        (result.locator ? '，定位到 ' + result.locator : '') + '。';
      box.querySelector('a').href = '/papers/' + ref + '?' + new URLSearchParams({uid});
      box.hidden = false;
    } catch (_) { /* Reading history is optional and scoped to this tab. */ }
  }
  window.addEventListener('pagehide', () => { sequence++; box.hidden = true; });
  window.addEventListener('pageshow', () => { void resume(); });
  window.addEventListener('focus', () => { void resume(); });
})();
