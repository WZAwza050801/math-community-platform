(() => {
  document.querySelectorAll('[data-formula-live]').forEach(preview => {
    const form = preview.closest('form');
    const input = form.querySelector('textarea[name="sourceMarkdown"]');
    const output = preview.querySelector('[data-formula-live-output]');
    const note = preview.querySelector('[data-formula-live-note]');
    const toggle = form.querySelector('[data-preview-toggle]');
    let timer, generation = 0, request;
    function invalidate() {
      generation += 1;
      clearTimeout(timer);
      if (request) request.abort();
      preview.hidden = true;
      output.replaceChildren();
    }
    function schedule() {
      invalidate();
      const current = generation;
      if (!input.value.includes('\\(') && !input.value.includes('$$')) return;
      timer = setTimeout(async () => {
        request = new AbortController();
        try {
          const response = await fetch('/api/v1/content/preview', {
            method: 'POST', credentials: 'same-origin', cache: 'no-store', signal: request.signal,
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({sourceMarkdown: input.value})
          });
          if (!response.ok) throw new Error('preview unavailable');
          const data = await response.json();
          if (current !== generation || !Array.isArray(data.blocks)) return;
          const formulas = [];
          data.blocks.forEach(block => {
            if (block.type === 'formula') formulas.push({text: block.text, inline: false});
            if (block.type === 'paragraph' && Array.isArray(block.inlines)) {
              block.inlines.forEach(item => { if (item.type === 'formula') formulas.push({text: item.text, inline: true}); });
            }
          });
          formulas.slice(-20).forEach(formula => {
            if (typeof formula.text !== 'string') return;
            const wrapper = document.createElement('div');
            wrapper.className = 'formula-scroll' + (formula.inline ? ' formula-inline' : '');
            const source = document.createElement('code');
            source.className = 'formula-src';
            source.textContent = formula.text;
            wrapper.append(source);
            output.append(wrapper);
          });
          note.textContent = formulas.length > 20 ? '（显示最近 20 个；完整内容请查看整篇预览）' : '';
          if (window.renderCommunityMath) window.renderCommunityMath(output);
          preview.hidden = !output.children.length || toggle.getAttribute('aria-pressed') === 'true';
        } catch (error) {
          if (current !== generation || error.name === 'AbortError') return;
          note.textContent = '暂时无法生成，正文仍在编辑框中。';
          preview.hidden = toggle.getAttribute('aria-pressed') === 'true';
        }
      }, 450);
    }
    input.addEventListener('compositionstart', invalidate);
    input.addEventListener('input', event => { if (!event.isComposing) schedule(); });
    input.addEventListener('compositionend', schedule);
    schedule();
  });
})();
