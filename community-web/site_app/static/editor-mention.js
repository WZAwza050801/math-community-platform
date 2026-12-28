(() => {
  document.querySelectorAll('[data-mention-panel]').forEach(panel => {
    const form = panel.closest('form');
    const input = form.querySelector('textarea[name="sourceMarkdown"]');
    const editingInput = window.EditorVisual?.get(form)?.inputElement || input;
    const options = panel.querySelector('[data-mention-options]');
    const status = panel.querySelector('[data-mention-status]');
    let timer, detectTimer, controller, generation = 0, active = -1, candidates = [], token, composing = false;
    editingInput.setAttribute('aria-autocomplete', 'list');
    editingInput.setAttribute('aria-controls', 'mention-options');
    editingInput.setAttribute('aria-expanded', 'false');

    function close() {
      generation += 1;
      clearTimeout(timer);
      clearTimeout(detectTimer);
      if (controller) controller.abort();
      panel.hidden = true;
      editingInput.setAttribute('aria-expanded', 'false');
      editingInput.removeAttribute('aria-activedescendant');
      candidates = [];
      active = -1;
    }
    function queueDetect() {
      close();
      detectTimer = setTimeout(() => { if (!composing && document.activeElement === editingInput) detect(); }, 0);
    }
    function currentToken() {
      if (input.selectionStart !== input.selectionEnd) return null;
      const before = input.value.slice(0, input.selectionStart);
      const match = /(^|[^A-Za-z0-9_@])@([^@\s\[\]()]{1,20})$/u.exec(before);
      if (!match) return null;
      const start = before.length - match[2].length - 1;
      const prefix = before.slice(0, start);
      if ((prefix.match(/(?<!\\)`/g) || []).length % 2) return null;
      return {query: match[2], start, end: before.length};
    }
    function highlight(index) {
      active = index;
      [...options.children].forEach((element, i) => element.setAttribute('aria-selected', String(i === index)));
      if (index >= 0) editingInput.setAttribute('aria-activedescendant', 'mention-option-' + index);
      else editingInput.removeAttribute('aria-activedescendant');
    }
    function insert(index) {
      const item = candidates[index], current = currentToken();
      if (!item || !current || !token || current.start !== token.start || current.query !== token.query) { close(); return; }
      const editor = window.EditorVisual?.get(form);
      if (!editor?.canCommand()) { close(); return; }
      editor.replaceRange('[@' + item.handle + '](/users/' + item.handle + ') ', current.start, current.end);
      close();
    }
    function detect() {
      close();
      if (composing || window.EditorVisual?.get(form)?.getSurface() === 'visual') return;
      token = currentToken();
      if (!token) return;
      const expected = token, currentGeneration = generation;
      timer = setTimeout(async () => {
        controller = new AbortController();
        try {
          const response = await fetch('/api/v1/user-suggestions?q=' + encodeURIComponent(expected.query), {
            credentials: 'same-origin', cache: 'no-store', signal: controller.signal
          });
          if (!response.ok) throw new Error('suggestions');
          const result = await response.json();
          const current = currentToken();
          if (generation !== currentGeneration || !current || current.query !== expected.query || current.start !== expected.start) return;
          candidates = Array.isArray(result.items) ? result.items.filter(item => item &&
            /^[a-z0-9-]{3,32}$/.test(item.handle) && typeof item.nickname === 'string').slice(0, 8) : [];
          options.replaceChildren();
          candidates.forEach((item, index) => {
            const option = document.createElement('div');
            option.id = 'mention-option-' + index;
            option.setAttribute('role', 'option');
            option.textContent = item.nickname + ' @' + item.handle;
            option.addEventListener('mousedown', event => event.preventDefault());
            option.addEventListener('click', () => insert(index));
            options.append(option);
          });
          panel.hidden = false;
          editingInput.setAttribute('aria-expanded', 'true');
          status.textContent = candidates.length ? '选择用户以插入主页链接；公开后每篇最多提醒 50 位用户。' : '没有匹配的用户。';
          highlight(candidates.length ? 0 : -1);
        } catch (error) {
          if (generation !== currentGeneration || error.name === 'AbortError') return;
          panel.hidden = false;
          editingInput.setAttribute('aria-expanded', 'true');
          status.textContent = '用户候选暂时不可用，可继续输入。';
        }
      }, 300);
    }
    input.addEventListener('compositionstart', () => { composing = true; close(); });
    input.addEventListener('compositionend', () => { composing = false; queueDetect(); });
    input.addEventListener('input', event => { if (!composing && !event.isComposing) queueDetect(); });
    editingInput.addEventListener('click', detect);
    editingInput.addEventListener('keyup', event => {
      if (['ArrowDown', 'ArrowUp', 'Enter', 'Escape'].includes(event.key) || event.isComposing) return;
      if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) detect();
    });
    editingInput.addEventListener('keydown', event => {
      if (panel.hidden || composing || event.isComposing) return;
      if (event.key === 'Escape') { event.preventDefault(); close(); }
      else if (candidates.length && ['ArrowDown', 'ArrowUp'].includes(event.key)) {
        event.preventDefault();
        highlight((active + (event.key === 'ArrowDown' ? 1 : -1) + candidates.length) % candidates.length);
      } else if (event.key === 'Enter' && active >= 0) { event.preventDefault(); insert(active); }
    }, true);
    editingInput.addEventListener('blur', () => { setTimeout(() => { if (document.activeElement !== editingInput) close(); }, 120); });
    form.addEventListener('editor-preview-open', close);
    form.addEventListener('editor-surface-change', close);
  });
})();
