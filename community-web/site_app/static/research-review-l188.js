/* Keep an account-specific review draft until the server acknowledges this exact submission. */
(() => {
  const form = document.querySelector('[data-review-draft]');
  if (!form) return;
  const status = form.querySelector('[data-review-draft-status]');
  const body = form.elements.body;
  const kind = form.elements.kind;
  const intent = form.elements.intent;
  const revision = form.elements.revision;
  const source = form.elements.source_hash;
  const key = `research-review-v1:${form.dataset.reviewDraft}`;
  const current = {revision: revision.value, source: source.value};
  try {
    const raw = sessionStorage.getItem(key);
    const saved = raw ? JSON.parse(raw) : null;
    const receipt = new URL(location.href).searchParams.get('review_receipt');
    if (saved && receipt && receipt === saved.intent) {
      sessionStorage.removeItem(key);
      status.textContent = '审校意见已保存。';
    } else if (saved && !body.value) {
      if (typeof saved.body === 'string' && typeof saved.intent === 'string' &&
          typeof saved.source === 'string' && typeof saved.revision === 'string' &&
          ['comment', 'needs_revision', 'consistent'].includes(saved.kind)) {
        body.value = saved.body;
        kind.value = saved.kind;
        intent.value = saved.intent;
        source.value = saved.source;
        revision.value = saved.revision;
        status.textContent = (saved.source !== current.source || saved.revision !== current.revision)
          ? '已恢复旧版本的意见；请先复制内容，再重新打开页面核对新版本。'
          : '已恢复本标签页中尚未确认提交的审校意见。';
      }
    }
    const save = () => {
      try {
        sessionStorage.setItem(key, JSON.stringify({body: body.value, kind: kind.value,
          intent: intent.value, source: source.value, revision: revision.value}));
      } catch (_) {
        status.textContent = '浏览器暂时无法保存草稿，请复制意见后再提交。';
      }
    };
    body.addEventListener('input', save);
    kind.addEventListener('change', save);
    form.addEventListener('submit', save);
  } catch (_) {
    status.textContent = '浏览器暂时无法恢复草稿，请复制意见后再提交。';
  }
})();
