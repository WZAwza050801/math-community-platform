/* Render archive text without changing its stored source or interpreting HTML. */
(() => {
  if (!window.katex) return;

  const escaped = (text, pos) => {
    let slashes = 0;
    while (pos > 0 && text[--pos] === '\\') slashes++;
    return slashes % 2 === 1;
  };

  function closing(text, delimiter, start, singleLine) {
    let pos = start;
    while ((pos = text.indexOf(delimiter, pos)) !== -1) {
      if (singleLine && text.slice(start, pos).includes('\n')) return -1;
      if (!escaped(text, pos) && !(delimiter === '$' && text[pos + 1] === '$') &&
          !(delimiter === '$' && /\s/.test(text[pos - 1] || ' '))) return pos;
      pos += delimiter.length;
    }
    return -1;
  }

  function render(root, options = {}) {
    const source = root.textContent;
    const fragment = document.createDocumentFragment();
    let cursor = 0, textStart = 0, failed = false;
    const budget = options.budget || { count: 0, attempts: 0 };
    while (cursor < source.length && budget.count < 150 && budget.attempts < 300) {
      // Code spans and fenced blocks are literal, including their delimiters.
      if (source[cursor] === '`' && !escaped(source, cursor)) {
        const fence = source.startsWith('```', cursor) ? '```' : '`';
        const end = closing(source, fence, cursor + fence.length, fence === '`');
        if (end !== -1) { cursor = end + fence.length; continue; }
      }
      let open = '', close = '', display = false;
      if (!escaped(source, cursor) && source.startsWith('$$', cursor)) {
        open = close = '$$'; display = true;
      } else if (!escaped(source, cursor) && source.startsWith('\\(', cursor)) {
        open = '\\('; close = '\\)';
      } else if (!escaped(source, cursor) && source.startsWith('\\[', cursor)) {
        open = '\\['; close = '\\]'; display = true;
      } else if (!escaped(source, cursor) && source[cursor] === '$' &&
                 source[cursor + 1] && !/\s|\$/.test(source[cursor + 1])) {
        open = close = '$';
      }
      if (!open) { cursor++; continue; }
      budget.attempts++;
      const end = closing(source, close, cursor + open.length, open === '$');
      if (end === -1) { failed = true; cursor += open.length; continue; }
      const raw = source.slice(cursor, end + close.length);
      const formula = source.slice(cursor + open.length, end);
      fragment.append(document.createTextNode(source.slice(textStart, cursor)));
      const wrapper = document.createElement(display ? 'div' : 'span');
      wrapper.className = display ? 'problem-math-display' : 'problem-math-inline';
      try {
        // Only an explicit content declaration can give \S its sphere meaning.
        if (formula.length > 10000 || (!options.sphere && !(options.macros && options.macros['\\S']) && /\\S(?![A-Za-z])/.test(formula))) throw new Error('ambiguous or long formula');
        // Only map bars that precede every possible text-mode command; otherwise
        // retain the original symbol and flag any unsupported glyphs.
        const textMode = formula.search(/\\(?:text[A-Za-z]*|operatorname|verb|url|href)(?![A-Za-z])/);
        const lastNorm = formula.lastIndexOf('\u2016');
        const safeNorm = lastNorm !== -1 && (textMode === -1 || lastNorm < textMode)
          && !Object.keys(options.macros || {}).length;
        let glyphWarning = false;
        window.katex.render(formula, wrapper, {
          displayMode: display, throwOnError: true, trust: false,
          maxSize: 10, maxExpand: 1000,
          strict: code => {
            if (code === 'unknownSymbol' || code === 'symbolNotInFont') { glyphWarning = true; return 'ignore'; }
            return 'warn';
          },
          macros: { '\\R': '\\mathbb{R}', '\\RR': '\\mathbb{R}', ...(safeNorm ? { '\u2016': '\\Vert' } : {}),
            ...(options.sphere ? { '\\S': '\\mathbb{S}' } : {}), ...(options.macros || {}) }
        });
        if (glyphWarning) failed = true;
      } catch (_) {
        failed = true;
        wrapper.textContent = raw;
        wrapper.classList.add('problem-math-fallback');
        wrapper.title = '公式暂无法排版，显示原文';
      }
      fragment.append(wrapper);
      cursor = end + close.length;
      textStart = cursor;
      budget.count++;
    }
    fragment.append(document.createTextNode(source.slice(textStart)));
    root.replaceChildren(fragment);
    if ((budget.count === 150 || budget.attempts === 300) && cursor < source.length) failed = true;
    if (failed && root.closest) {
      const container = root.closest('.problem-section') || root.closest('[data-math-warning-container]');
      const warning = container?.querySelector('[data-math-warning]');
      if (warning) warning.hidden = false;
    }
    return failed;
  }
  function renderStatement(root, options = {}) {
    const marker = '<!-- problem-markdown-v1 -->';
    const source = root.textContent;
    if (!source.startsWith(marker + '\n') && !source.startsWith(marker + '\r\n')) {
      render(root, options);
      return;
    }
    const lines = source.slice(marker.length).replace(/\r\n/g, '\n').split('\n');
    let sphere = false;
    const sections = [];
    let paragraph = [];
    const flush = () => { if (paragraph.length) sections.push({ type: 'paragraph', text: paragraph.join('\n') }); paragraph = []; };
    for (const line of lines) {
      if (line === '<!-- math-macros: sphere -->' && sections.length === 0 && paragraph.length === 0) { sphere = true; continue; }
      if (!line.trim()) { flush(); continue; }
      if (line.startsWith('## ') || line.startsWith('### ')) {
        flush();
        const level = line.startsWith('### ') ? 3 : 2;
        sections.push({ type: 'heading', level, text: line.slice(level + 1) });
      } else paragraph.push(line);
    }
    flush();
    const fragment = document.createDocumentFragment();
    const section = root.closest('.problem-section');
    if (section) section.classList.add('problem-structured');
    let hasTitle = false;
    const budget = { count: 0, attempts: 0 };
    let failed = false;
    for (const item of sections) {
      if (item.type === 'heading' && item.level === 2 && section && !hasTitle) {
        const heading = section.querySelector('#problem-statement');
        if (heading) {
          heading.textContent = item.text;
          failed = render(heading, { ...options, sphere, budget }) || failed;
          hasTitle = true;
          continue;
        }
      }
      const block = document.createElement(item.type === 'heading' ? 'h3' : 'div');
      block.className = item.type === 'heading' ? 'problem-prose-heading' : 'problem-paragraph';
      block.textContent = item.text;
      failed = render(block, { ...options, sphere, budget }) || failed;
      fragment.append(block);
    }
    root.replaceChildren(fragment);
    if (section && failed) {
      const warning = section.querySelector('[data-math-warning]');
      if (warning) warning.hidden = false;
    }
  }
  let roots = Array.from(document.querySelectorAll('[data-problem-math]'));
  const originals = new WeakMap();
  function fitInlineMath(targets = roots) {
    targets.forEach(root => {
      if (!root.querySelectorAll || !root.clientWidth) return;
      root.querySelectorAll('.problem-math-inline').forEach(wrapper => {
        const math = wrapper.querySelector('.katex');
        if (math) {
          wrapper.classList.remove('is-wide');
          const width = Array.from(math.getClientRects()).reduce((total, rect) => total + rect.width, 0);
          wrapper.classList.toggle('is-wide', width > root.clientWidth);
        }
      });
    });
  }
  function titleMacros(root) {
    const raw = root.dataset && root.dataset.problemTitleMacros;
    if (!raw) return {};
    try {
      const values = JSON.parse(raw);
      if (!values || typeof values !== 'object' || Array.isArray(values) || Object.keys(values).length > 100) return {};
      if (Object.entries(values).some(([name, value]) => !/^\\[A-Za-z]+$/.test(name) || typeof value !== 'string' || value.length > 200)) return {};
      return values;
    } catch (_) { return {}; }
  }
  roots.forEach(root => { originals.set(root, root.textContent); renderStatement(root, { macros: titleMacros(root) }); });
  function fitAllInlineMath() {
    fitInlineMath();
    fitInlineMath(Array.from(document.querySelectorAll('#problem-statement')));
  }
  fitAllInlineMath();
  window.renderArchiveProblemMath = root => {
    originals.set(root, root.textContent);
    renderStatement(root, { macros: titleMacros(root) });
    roots.push(root);
    fitInlineMath([root]);
  };
  const previewButton = document.querySelector && document.querySelector('[data-source-macro-preview]');
  const statementRoot = document.querySelector && document.querySelector('[data-problem-statement-source]');
  if (previewButton && statementRoot) {
    let macros = {};
    try { macros = JSON.parse(previewButton.dataset.sourceMacroPreview); } catch (_) { return; }
    previewButton.addEventListener('click', () => {
      const enabled = previewButton.getAttribute('aria-pressed') !== 'true';
      statementRoot.textContent = originals.get(statementRoot);
      const warning = statementRoot.closest('.problem-section')?.querySelector('[data-math-warning]');
      if (warning) warning.hidden = true;
      renderStatement(statementRoot, { macros: enabled ? macros : {} });
      fitAllInlineMath();
      previewButton.setAttribute('aria-pressed', String(enabled));
      previewButton.textContent = enabled ? '恢复默认排版' : '预览来源候选宏';
    });
  }
  if (window.addEventListener) window.addEventListener('resize', fitAllInlineMath);
})();
