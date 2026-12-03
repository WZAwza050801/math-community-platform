(() => {
  function targetFrom(value) {
    try {
      const url = new URL(value, location.origin);
      if (url.origin !== location.origin) return null;
      const topic = /^\/discussions\/([1-9]\d*)\/?$/.exec(url.pathname);
      const anchors = /^#post-([1-9]\d*)$/.exec(url.hash);
      const numbers = url.searchParams.getAll('postNumber');
      if (!topic || numbers.length > 1 || (url.hash && !anchors) ||
          (numbers.length && !/^[1-9]\d*$/.test(numbers[0])) || (!numbers.length && !anchors) ||
          (numbers.length && anchors && numbers[0] !== anchors[1])) return null;
      const topicId = Number(topic[1]), postNumber = Number(numbers.length ? numbers[0] : anchors[1]);
      if (!Number.isSafeInteger(topicId) || !Number.isSafeInteger(postNumber)) return null;
      return {topicId, postNumber};
    } catch (_) { return null; }
  }

  document.querySelectorAll('[data-inline-quote-menu]').forEach(menu => {
    const form = menu.closest('form');
    const source = form.querySelector('textarea[name="sourceMarkdown"]');
    const field = menu.querySelector('[data-inline-quote-url]');
    const button = menu.querySelector('[data-inline-quote-insert]');
    const status = menu.querySelector('[data-inline-quote-status]');
    if (!source || !field || !button || !status) return;
    menu.hidden = false;

    async function insert() {
      if (button.disabled) return;
      const editor = window.EditorVisual?.get(form);
      if (!editor?.canCommand()) { status.textContent = '请返回源码编辑后插入引用。'; return; }
      const expectedVersion = editor.snapshot().version;
      const expectedDraftEpoch = editor.getDraftEpoch();
      if (source.closest('[data-editor-source]')?.hidden) {
        status.textContent = '请先返回编辑，再选择插入位置。';
        return;
      }
      const raw = field.value.trim(), target = targetFrom(raw);
      if (!target) { status.textContent = '请填写本网站的原楼链接，并包含楼层号。'; return; }
      const text = source.value, start = source.selectionStart, end = source.selectionEnd;
      const direction = source.selectionDirection;
      button.disabled = true;
      status.textContent = '正在核对原楼…';
      try {
        const path = `/api/v1/discussions/${target.topicId}/post-window?postNumber=${target.postNumber}&limit=1`;
        const response = await fetch(path, {credentials: 'same-origin', cache: 'no-store'});
        if (!response.ok) throw new Error('unavailable');
        const result = await response.json();
        const post = Array.isArray(result.posts) && result.posts.find(item => item.postNumber === target.postNumber);
        if (result.targetState !== 'visible' || !post || !Number.isSafeInteger(post.version) || post.version < 1) {
          throw new Error('unavailable');
        }
        if (editor.getDraftEpoch() !== expectedDraftEpoch || field.value.trim() !== raw || source.value !== text || source.selectionStart !== start ||
            source.selectionEnd !== end || source.selectionDirection !== direction ||
            source.closest('[data-editor-source]')?.hidden) {
          status.textContent = '草稿、正文、光标或链接已变化，请重新选择位置后插入。';
          return;
        }
        const cursor = direction === 'backward' ? start : end;
        // Separate an insertion at the end of a bare URL so it remains a quote.
        let urlStart = cursor;
        while (urlStart > 0 && !/[\s<>，。！？；：、（）【】《》「」『』“”‘’]/.test(text[urlStart - 1])) urlStart--;
        const precedingUrl = /https?:\/\//i.test(text.slice(urlStart, cursor));
        const marker = `${precedingUrl ? ' ' : ''}:floor[${target.topicId}:${target.postNumber}:${post.version}]:`;
        if (!editor.replaceRange(marker, cursor, cursor, undefined, expectedVersion)) {
          status.textContent = '无法插入，请重新选择光标位置后重试。';
          return;
        }
        field.value = '';
        status.textContent = '已插入引用。';
        menu.open = false;
      } catch (_) {
        status.textContent = '原楼暂时无法引用，请检查链接或稍后重试。';
      } finally {
        button.disabled = false;
      }
    }

    button.addEventListener('click', () => { void insert(); });
    field.addEventListener('keydown', event => {
      if (event.key === 'Enter' && !event.isComposing) { event.preventDefault(); void insert(); }
    });
  });
})();
