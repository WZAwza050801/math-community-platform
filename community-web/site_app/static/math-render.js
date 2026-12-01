/* Render only server-identified formula nodes; keep their original text available. */
(() => {
  function addCopy(container, source) {
    const copy = document.createElement('button');
    copy.type = 'button';
    copy.className = 'formula-source-toggle';
    copy.textContent = '复制 LaTeX';
    const status = document.createElement('span');
    status.className = 'meta';
    status.setAttribute('role', 'status');
    copy.addEventListener('click', async () => {
      try {
        if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error('clipboard unavailable');
        await navigator.clipboard.writeText(source.textContent);
        status.textContent = '已复制。';
      } catch (_) {
        source.hidden = false;
        const toggle = container.querySelector('[aria-expanded]');
        if (toggle) { toggle.textContent = '收起源码'; toggle.setAttribute('aria-expanded', 'true'); }
        status.textContent = '请手动选择并复制源码。';
      }
    });
    container.append(copy, status);
  }
  const renderMath = (root) => {
    if (!window.katex) return;
    root.querySelectorAll('.formula-scroll > .formula-src').forEach((source) => {
      const text = source.textContent;
      const container = source.parentElement;
      const rendered = document.createElement('span');
      try {
        if (text.length > 10000) throw new Error('formula too long');
        window.katex.render(text, rendered, {
          displayMode: !container.classList.contains('formula-inline'),
          throwOnError: true,
          trust: false,
          maxSize: 10,
          maxExpand: 1000,
          macros: {}
        });
      } catch (_) {
        const message = document.createElement('span');
        message.className = 'formula-error';
        message.textContent = '公式无法排版，保留源码。';
        container.appendChild(message);
        addCopy(container, source);
        return;
      }
      source.hidden = true;
      container.insertBefore(rendered, source);
      const toggle = document.createElement('button');
      toggle.type = 'button';
      toggle.className = 'formula-source-toggle';
      toggle.textContent = '查看源码';
      toggle.setAttribute('aria-expanded', 'false');
      toggle.addEventListener('click', () => {
        source.hidden = !source.hidden;
        toggle.textContent = source.hidden ? '查看源码' : '收起源码';
        toggle.setAttribute('aria-expanded', String(!source.hidden));
      });
      container.insertBefore(toggle, source);
      addCopy(container, source);
    });
  };
  window.renderCommunityMath = renderMath;
  renderMath(document);
})();
