(() => {
  document.querySelectorAll('[data-content-preview]').forEach((preview) => {
    const form = preview.closest('form');
    const input = form.querySelector('textarea[name="sourceMarkdown"]');
    const toggle = form.querySelector('[data-preview-toggle]');
    const button = toggle || preview.querySelector('[data-preview-button]');
    const source = form.querySelector('[data-editor-source]');
    const output = preview.querySelector('[data-preview-output]');
    const status = preview.querySelector('[data-preview-status]');
    const formulaLive = form.querySelector('[data-formula-live]');
    const emojiMenu = form.querySelector('[data-emoji-menu]');
    const editingButtons = toggle ? form.querySelectorAll('[data-math-template], [data-editor-history], [data-editor-size], [data-editor-color]') : [];
    let generation = 0;
    let activePreview = false;
    function revealPreviewStart() {
      const focused = document.activeElement;
      if (!toggle || !output.firstElementChild || (focused !== toggle && focused !== input && focused !== document.body)) return;
      const viewport = window.visualViewport;
      const top = viewport ? viewport.offsetTop : 0;
      const bottom = top + (viewport ? viewport.height : window.innerHeight);
      const buttonRect = toggle.getBoundingClientRect();
      if (buttonRect.bottom <= top || buttonRect.top >= bottom) return;
      const content = output.firstElementChild.getBoundingClientRect();
      const amount = Math.min(content.bottom, content.top + 32) + 8 - bottom;
      // Keep the focused toggle on screen; never pull a reader back from elsewhere.
      const room = buttonRect.top - top - 8;
      if (amount > 0 && room > 0) window.scrollBy(0, Math.min(amount, room));
    }
    function editingMode() {
      if (!toggle || !source) return;
      source.hidden = false;
      if (formulaLive) formulaLive.hidden = !formulaLive.querySelector('.formula-scroll');
      if (emojiMenu) emojiMenu.hidden = false;
      toggle.setAttribute('aria-pressed', 'false');
      toggle.textContent = '整篇预览';
      editingButtons.forEach(item => { item.disabled = false; });
    }
    input.addEventListener('input', () => {
      generation += 1;
      activePreview = false;
      editingMode();
      output.hidden = true;
      output.replaceChildren();
      status.textContent = '内容已更改，请更新预览。';
    });
    const attachmentStates = [form.elements.attachmentIdsJson, form.elements.attachmentId].filter(Boolean);
    attachmentStates.forEach(attachmentState => attachmentState.addEventListener('change', () => {
      if (!activePreview) return;
      generation += 1;
      activePreview = false;
      editingMode();
      output.hidden = true;
      output.replaceChildren();
      status.textContent = '附件已变化，请重新预览。';
    }));
    button.addEventListener('click', async () => {
      if (toggle && toggle.getAttribute('aria-pressed') === 'true') {
        generation += 1;
        activePreview = false;
        editingMode();
        output.hidden = true;
        status.textContent = '已返回编辑，内容仍在。';
        input.focus();
        return;
      }
      const current = ++generation;
      output.hidden = true;
      output.replaceChildren();
      if (!input.value.trim()) {
        status.textContent = '请先填写正文。';
        return;
      }
      activePreview = true;
      status.textContent = '正在生成预览…';
      try {
        const response = await fetch('/api/v1/content/preview', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          cache: 'no-store',
          credentials: 'same-origin',
          body: JSON.stringify({ sourceMarkdown: input.value })
        });
        if (!response.ok) throw new Error('preview unavailable');
        const result = await response.json();
        if (current !== generation) return;
        if (typeof result.html !== 'string') throw new Error('invalid response');
        output.innerHTML = result.html;
        if (form.elements.attachmentIdsJson) {
          let files = [];
          try { files = JSON.parse(form.elements.attachmentIdsJson.value); } catch (_) {}
          if (Array.isArray(files)) {
            const staged = new Map(files.filter(file => file && /^file-[0-9a-f]{32}$/.test(file.id))
              .map(file => [file.id, typeof file.mediaType === 'string' ? file.mediaType : '']));
            output.querySelectorAll('img[src^="/api/v1/attachments/"]').forEach(img => {
              const match = /^\/api\/v1\/attachments\/(file-[0-9a-f]{32})\/content$/.exec(img.getAttribute('src'));
              if (match && staged.has(match[1])) img.src = '/api/v1/me/file-drafts/' + match[1] + '/content';
            });
            output.querySelectorAll('a[href^="/api/v1/attachments/"]').forEach(link => {
              const match = /^\/api\/v1\/attachments\/(file-[0-9a-f]{32})\/content$/.exec(link.getAttribute('href'));
              if (match && staged.has(match[1])) {
                const media = staged.get(match[1]);
                link.href = media === 'application/pdf' ? '/pdf-preview/draft/' + match[1] : '/api/v1/me/file-drafts/' + match[1] + '/content';
                if (media === 'application/pdf' || media.startsWith('image/')) {
                  link.target = '_blank';
                  link.rel = 'noopener noreferrer';
                }
              }
            });
          }
        }
        if (window.renderCommunityMath) window.renderCommunityMath(output);
        output.hidden = false;
        if (toggle && source) {
          form.dispatchEvent(new Event('editor-preview-open'));
          source.hidden = true;
          if (formulaLive) formulaLive.hidden = true;
          if (emojiMenu) { emojiMenu.open = false; emojiMenu.hidden = true; }
          toggle.setAttribute('aria-pressed', 'true');
          toggle.textContent = '返回编辑';
          editingButtons.forEach(item => { item.disabled = true; });
          revealPreviewStart();
        }
        status.textContent = '预览仅供核对，尚未发表。';
      } catch (_) {
        if (current === generation) {
          activePreview = false;
          status.textContent = '暂时无法预览，正文仍在编辑框中。';
        }
      }
    });
  });
})();
