(() => {
  document.querySelectorAll('[data-content-preview]').forEach((preview) => {
    const form = preview.closest('form');
    const input = form.querySelector('textarea[name="sourceMarkdown"]');
    const toggle = form.querySelector('[data-preview-toggle]');
    const button = toggle || preview.querySelector('[data-preview-button]');
    const source = form.querySelector('[data-editor-source]');
    const workspace = form.querySelector('[data-editor-workspace]');
    const output = preview.querySelector('[data-preview-output]');
    const status = preview.querySelector('[data-preview-status]');
    const formulaLive = form.querySelector('[data-formula-live]');
    const emojiMenu = form.querySelector('[data-emoji-menu]');
    const editingButtons = toggle ? form.querySelectorAll('[data-math-template], [data-editor-history], [data-editor-size], [data-editor-color], [data-math-keyboard-open]') : [];
    const live = Boolean(workspace && toggle && source);
    const editor = () => window.EditorVisual?.get(form);
    const wide = window.matchMedia('(min-width: 960px)');
    // Use the layout viewport for mode decisions; cached media notifications may lag.
    let isWide = window.innerWidth >= 960;
    let viewportFrame = null;
    let generation = 0;
    let timer, request;
    let composing = false;
    let previewOnly = false;
    let hasOutput = false;

    function invalidate() {
      generation += 1;
      clearTimeout(timer);
      if (request) request.abort();
      request = null;
      hasOutput = false;
      output.hidden = true;
      output.replaceChildren();
      output.setAttribute('aria-busy', 'false');
    }
    function revealPreviewStart() {
      const focused = document.activeElement;
      if (!toggle || !output.firstElementChild || (focused !== toggle && focused !== input && focused !== document.body && !editor()?.ownsFocus(focused))) return;
      const viewport = window.visualViewport;
      const top = viewport ? viewport.offsetTop : 0;
      const bottom = top + (viewport ? viewport.height : window.innerHeight);
      const buttonRect = toggle.getBoundingClientRect();
      if (buttonRect.bottom <= top || buttonRect.top >= bottom) return;
      const content = output.firstElementChild.getBoundingClientRect();
      const amount = Math.min(content.bottom, content.top + 32) + 8 - bottom;
      const room = buttonRect.top - top - 8;
      if (amount > 0 && room > 0) window.scrollBy(0, Math.min(amount, room));
    }
    function renderMode() {
      if (!toggle || !source) return;
      isWide = window.innerWidth >= 960;
      if (live) {
        workspace.dataset.editorLayout = previewOnly ? 'preview' : isWide ? 'split' : 'source';
        // Hide the entire region, including status, in narrow source mode.
        preview.hidden = !isWide && !previewOnly;
      }
      source.hidden = previewOnly;
      if (formulaLive) formulaLive.hidden = previewOnly || !formulaLive.querySelector('.formula-scroll');
      if (emojiMenu) {
        if (previewOnly) emojiMenu.open = false;
        emojiMenu.hidden = previewOnly;
      }
      toggle.setAttribute('aria-pressed', String(previewOnly));
      const currentEditor = editor();
      currentEditor?.setPreviewOnly(previewOnly);
      toggle.textContent = previewOnly ? (currentEditor?.getSurface() === 'visual' ? '返回可视编辑' : '返回源码编辑') : '整篇预览';
      editingButtons.forEach(item => { item.disabled = previewOnly || (currentEditor?.getSurface() === 'visual' && !item.matches('[data-editor-history]')); });
      output.hidden = !hasOutput || (live && !isWide && !previewOnly);
    }
    function rewriteDraftAttachments() {
      if (!form.elements.attachmentIdsJson) return;
      let files = [];
      try { files = JSON.parse(form.elements.attachmentIdsJson.value); } catch (_) {}
      if (!Array.isArray(files)) return;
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
    async function refresh(openPreview = false) {
      invalidate();
      if (composing) {
        status.textContent = '输入法组合结束后更新预览。';
        return;
      }
      if (!input.value.trim()) {
        status.textContent = '请先填写正文；预览不会发表内容。';
        return;
      }
      const current = generation;
      const markdown = input.value;
      request = new AbortController();
      output.setAttribute('aria-busy', 'true');
      status.textContent = '正在生成预览…';
      try {
        const response = await fetch('/api/v1/content/preview', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          cache: 'no-store',
          credentials: 'same-origin',
          signal: request.signal,
          body: JSON.stringify({ sourceMarkdown: markdown })
        });
        if (!response.ok) throw new Error('preview unavailable');
        const result = await response.json();
        if (current !== generation || composing) return;
        if (typeof result.html !== 'string') throw new Error('invalid response');
        output.innerHTML = result.html;
        rewriteDraftAttachments();
        if (window.renderCommunityMath) window.renderCommunityMath(output);
        hasOutput = true;
        output.hidden = false;
        if (openPreview && toggle && source) {
          editor()?.captureSelection();
          previewOnly = true;
          form.dispatchEvent(new Event('editor-preview-open'));
        }
        renderMode();
        // Automatic updates must not move the editor's focus or scroll position.
        if (openPreview) revealPreviewStart();
        status.textContent = '预览仅供核对，尚未发表。';
      } catch (error) {
        if (current === generation && error.name !== 'AbortError') {
          previewOnly = false;
          renderMode();
          status.textContent = '暂时无法预览，正文仍在；可继续编辑或点击整篇预览重试。';
        }
      } finally {
        if (current === generation) {
          request = null;
          output.setAttribute('aria-busy', 'false');
        }
      }
    }
    function schedule() {
      invalidate();
      renderMode();
      if (composing) {
        status.textContent = '输入法组合结束后更新预览。';
      } else if (live && (isWide || previewOnly)) {
        status.textContent = input.value.trim() ? '正文已更改，正在等待更新预览…' : '请先填写正文；预览不会发表内容。';
        if (input.value.trim()) timer = setTimeout(() => refresh(), 450);
      } else {
        status.textContent = '内容已更改，可点击整篇预览核对。';
      }
    }
    input.addEventListener('compositionstart', () => {
      composing = true;
      schedule();
    });
    input.addEventListener('compositionend', () => {
      composing = false;
      schedule();
    });
    input.addEventListener('input', event => {
      // A restored draft or an insertion returns a narrow editor to its source.
      if (!composing && !event.isComposing) previewOnly = false;
      if (event.isComposing) composing = true;
      schedule();
    });
    [form.elements.attachmentIdsJson, form.elements.attachmentId].filter(Boolean).forEach(field => {
      field.addEventListener('change', schedule);
    });
    button.addEventListener('click', () => {
      if (previewOnly) {
        previewOnly = false;
        schedule();
        if (editor()) editor().focusActiveSurface();
        else input.focus();
        return;
      }
      editor()?.captureSelection();
      void refresh(true);
    });
    function syncViewport() {
      if (isWide !== (window.innerWidth >= 960)) {
        // A breakpoint change shares the input/IME guards and stale-response protection.
        schedule();
      } else {
        // Same-breakpoint resizing must not abort output or restart the debounce.
        renderMode();
      }
    }
    function viewportChanged() {
      syncViewport();
      if (viewportFrame !== null) return;
      viewportFrame = requestAnimationFrame(() => {
        viewportFrame = null;
        syncViewport();
      });
    }
    form.addEventListener?.('editor-controller-ready', renderMode);
    form.addEventListener?.('editor-surface-change', renderMode);
    if (live) {
      wide.addEventListener('change', viewportChanged);
      window.addEventListener('resize', viewportChanged);
      schedule();
    }
  });
})();
