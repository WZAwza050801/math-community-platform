(() => {
  'use strict';
  const Model = typeof module === 'object' && module.exports ? require('./editor-source-model.js') : globalThis.EditorSourceModel;

  // The model remains the source authority; this controller adds DOM-independent
  // input adoption and explicit draft-history boundaries.
  function create(source, options = {}) {
    let model = Model.create(source, options);
    function snapshot() { return model.snapshot(); }
    function commit(patches, {origin, before, after, version = snapshot().version}) {
      const previous = snapshot();
      if (before) {
        const selected = model.setSelection({expectedVersion: version, selection: before});
        if (!selected.ok) return selected;
      }
      const result = model.transact({expectedVersion: version, origin, patches, selection: after});
      // Cursor capture is part of the attempted edit; a refusal is atomic too.
      if ((!result.ok || !result.changed) && snapshot().version === previous.version) {
        model.setSelection({expectedVersion: previous.version, selection: previous.selection});
      }
      return !result.ok || result.changed ? result : {...result, selection: previous.selection};
    }
    function apply(text, {origin = 'source', before, after, version = snapshot().version} = {}) {
      const state = snapshot();
      let start = 0, end = state.sourceMarkdown.length, nextEnd = text.length;
      while (start < end && start < nextEnd && state.sourceMarkdown[start] === text[start]) start++;
      while (end > start && nextEnd > start && state.sourceMarkdown[end - 1] === text[nextEnd - 1]) { end--; nextEnd--; }
      // A minimal diff may split an emoji's surrogate pair.
      while (start > 0 && (!Model.isUtf16Boundary(state.sourceMarkdown, start) || !Model.isUtf16Boundary(text, start))) start--;
      while (end < state.sourceMarkdown.length && !Model.isUtf16Boundary(state.sourceMarkdown, end)) { end++; nextEnd++; }
      while (nextEnd < text.length && !Model.isUtf16Boundary(text, nextEnd)) { end++; nextEnd++; }
      const selection = after || {anchor: nextEnd, focus: nextEnd};
      return commit([{start, end, expected: state.sourceMarkdown.slice(start, end), text: text.slice(start, nextEnd)}],
        {version, origin, before, after: selection});
    }
    function applyLeaf({leafId, start, end, expected, text, before, after, version = snapshot().version}) {
      const leaf = model.project().ranges.find(range => range.id === leafId);
      if (!leaf || options.capability !== 'source-leaves-v1') return {ok: false, error: 'invalid_leaf'};
      if (leaf.kind !== 'text' || !leaf.editable || start < leaf.start || end > leaf.end) return {ok: false, error: 'protected_range'};
      return commit([{leafId, start, end, expected, text}], {version, origin: 'projection', before, after});
    }
    return {
      snapshot, project: () => model.project(), apply, applyLeaf,
      undo: () => model.undo(snapshot().version), redo: () => model.redo(snapshot().version),
      reset(text) { model = Model.create(text, options); },
    };
  }

  // A one-way source projection. Node identities, not DOM attributes, grant
  // access to a leaf. Readonly atoms never contribute rendered-text lengths.
  function projectionDOM(surface) {
    let records = [], nodes = new Map(), shapes = new Map(), restored;
    const marks = {strong: 'strong', em: 'em', del: 'del', u: 'u'};
    const children = node => [...node.childNodes];
    const attrs = node => [...node.attributes].map(attr => [attr.name, attr.value]).sort((a, b) => a[0].localeCompare(b[0]));
    function controlledAttrs(node, names) {
      const shape = shapes.get(node);
      shape.attrs = [...shape.attrs.filter(([name]) => !names.includes(name)), ...attrs(node).filter(([name]) => names.includes(name))]
        .sort((a, b) => a[0].localeCompare(b[0]));
    }
    function remember(node) {
      shapes.set(node, {children: children(node), attrs: attrs(node)});
      children(node).filter(child => child.nodeType === 1).forEach(remember);
    }
    function build(project, previewOnly) {
      records = []; nodes = new Map(); shapes = new Map(); restored = null;
      surface.replaceChildren();
      let block, blockId;
      for (const range of project.ranges) {
        if (blockId !== range.blockId) {
          blockId = range.blockId;
          block = document.createElement('span');
          block.className = 'editor-projection-block';
          if (range.blockKind === 'heading' && Number.isInteger(range.level) && range.level >= 1 && range.level <= 6) {
            block.setAttribute('role', 'heading'); block.setAttribute('aria-level', String(range.level));
          }
          surface.append(block);
        }
        const editable = range.kind === 'text' && range.editable === true && range.marks.length <= 1 && range.marks.every(mark => Object.hasOwn(marks, mark));
        const element = document.createElement(editable && range.marks.length ? marks[range.marks[0]] : 'span');
        element.dataset.editorLeaf = range.id;
        element.dataset.editorLeafKind = range.kind;
        element.contentEditable = editable && !previewOnly ? 'plaintext-only' : 'false';
        element.setAttribute('aria-readonly', String(!editable || previewOnly));
        if (editable) element.setAttribute('tabindex', '0');
        if (range.kind === 'delimiter') { element.hidden = true; element.setAttribute('aria-hidden', 'true'); }
        if (range.kind === 'math') element.setAttribute('title', '公式源码，只读；请返回源码编辑');
        element.append(document.createTextNode(range.raw)); block.append(element);
        const record = {range, element, editable}; records.push(record);
        nodes.set(element, record); nodes.set(element.firstChild, record);
      }
      // Empty documents deliberately have no synthetic editable leaf.
      remember(surface);
    }
    function setReadonly(value) {
      for (const record of records) {
        record.element.contentEditable = record.editable && !value ? 'plaintext-only' : 'false';
        record.element.setAttribute('aria-readonly', String(!record.editable || value));
        controlledAttrs(record.element, ['contenteditable', 'aria-readonly']);
      }
      controlledAttrs(surface, ['contenteditable', 'aria-readonly', 'hidden']);
    }
    function recordAt(node) {
      for (let at = node; at && at !== surface; at = at.parentNode) if (nodes.has(at)) return nodes.get(at);
      return null;
    }
    function textOffset(record, node, offset) {
      if (node === record.element) {
        if (!Number.isInteger(offset) || offset < 0 || offset > node.childNodes.length) return null;
        const preceding = children(node).slice(0, offset);
        if (preceding.some(child => child.nodeType !== 3)) return null;
        return preceding.reduce((sum, child) => sum + child.textContent.length, 0);
      }
      if (node.nodeType !== 3 || node.parentNode !== record.element || offset < 0 || offset > node.textContent.length) return null;
      let total = offset;
      for (const child of record.element.childNodes) {
        if (child === node) return total;
        if (child.nodeType !== 3) return null;
        total += child.textContent.length;
      }
      return null;
    }
    function edge(node, end) {
      const record = nodes.get(node);
      if (record) return end ? record.range.end : record.range.start;
      const list = children(node);
      return list.length ? edge(list[end ? list.length - 1 : 0], end) : null;
    }
    function offset(node, at) {
      const record = recordAt(node);
      if (record) {
        const local = textOffset(record, node, at);
        if (local === null) return null;
        if (record.editable) return record.range.start + local;
        return local === 0 ? record.range.start : record.range.end;
      }
      if (node !== surface && !surface.contains(node)) return null;
      if (node.nodeType !== 1 || !Number.isInteger(at) || at < 0 || at > node.childNodes.length) return null;
      if (at < node.childNodes.length) return edge(node.childNodes[at], false);
      return at ? edge(node.childNodes[at - 1], true) : 0;
    }
    function sameDOM(selection, saved) {
      return saved && selection.anchorNode === saved.anchorNode && selection.focusNode === saved.focusNode &&
        selection.anchorOffset === saved.anchorOffset && selection.focusOffset === saved.focusOffset;
    }
    function selection(fallback, source) {
      const selected = document.getSelection();
      if (!selected || !surface.contains(selected.anchorNode) || !surface.contains(selected.focusNode)) return fallback;
      if (sameDOM(selected, restored)) return restored.logical;
      restored = null;
      const result = {anchor: offset(selected.anchorNode, selected.anchorOffset), focus: offset(selected.focusNode, selected.focusOffset)};
      return Model.isUtf16Boundary(source, result.anchor) && Model.isUtf16Boundary(source, result.focus) ? result : fallback;
    }
    function point(at) {
      const visible = records.filter(record => record.range.kind !== 'delimiter');
      const record = visible.find(item => item.editable && at >= item.range.start && at <= item.range.end) ||
        visible.find(item => at >= item.range.start && at <= item.range.end) || visible.find(item => item.range.start > at) || visible[visible.length - 1];
      if (!record) return {node: surface, at: 0};
      if (record.editable) return {node: record.element.firstChild, at: Math.max(0, Math.min(at - record.range.start, record.range.raw.length))};
      const parent = record.element.parentNode, index = children(parent).indexOf(record.element);
      return {node: parent, at: index + (at > record.range.start ? 1 : 0)};
    }
    function restore(logical) {
      const anchor = point(logical.anchor), focus = point(logical.focus), selected = document.getSelection();
      if (!selected) return;
      selected.setBaseAndExtent(anchor.node, anchor.at, focus.node, focus.at);
      restored = {anchorNode: selected.anchorNode, anchorOffset: selected.anchorOffset,
        focusNode: selected.focusNode, focusOffset: selected.focusOffset, logical: {...logical}};
    }
    function leafFor(selected) {
      const start = Math.min(selected.anchor, selected.focus), end = Math.max(selected.anchor, selected.focus);
      const current = document.getSelection();
      const anchor = current && recordAt(current.anchorNode), focus = current && recordAt(current.focusNode);
      // Endpoint affinity matters at a readonly boundary; offsets alone cannot
      // authorize an insertion originating in an atom or hidden delimiter.
      if (!anchor || anchor !== focus || !anchor.editable) return null;
      return start >= anchor.range.start && end <= anchor.range.end ? anchor : null;
    }
    function valid(target) {
      for (const [node, shape] of shapes) {
        if (JSON.stringify(attrs(node)) !== JSON.stringify(shape.attrs)) return false;
        if (target && node === target.element) {
          if (children(node).some(child => child.nodeType !== 3)) return false;
        } else if (children(node).length !== shape.children.length || children(node).some((child, i) => child !== shape.children[i])) return false;
      }
      return records.every(record => record === target || record.element.textContent === record.range.raw);
    }
    return {build, setReadonly, selection, restore, leafFor, valid,
      focus(selected) { const record = records.find(item => item.editable && selected.focus >= item.range.start && selected.focus <= item.range.end); (record?.element || surface).focus(); },
      editable: () => records.some(record => record.editable)};
  }

  const controllers = new WeakMap();
  function attach(form) {
    if (controllers.has(form)) return controllers.get(form);
    const sourceEditor = globalThis.EditorCodeMirror?.mount(form);
    if (sourceEditor) {
      controllers.set(form, sourceEditor);
      form.dispatchEvent(new Event('editor-controller-ready'));
      return sourceEditor;
    }
    const input = form.querySelector('textarea[name="sourceMarkdown"]');
    if (!input || !Model) return null;
    const surface = form.querySelector('[data-editor-visual]');
    const sourceLabel = input.closest('label');
    const region = form.querySelector('[data-editor-source]');
    const status = form.querySelector('[data-editor-visual-status]');
    const buttons = [...form.querySelectorAll('[data-editor-surface]')];
    const capability = buttons.find(button => button.dataset.editorSurface === 'visual')?.dataset.editorCapability;
    const leaves = capability === 'source-leaves-v1';
    const core = create(input.value, leaves ? {capability} : {});
    const projection = leaves && surface ? projectionDOM(surface) : null;
    let renderedVersion = -1, renderedEpoch = -1;
    let pendingLeaf = null, composition = null, lateComposition = false;
    let draftEpoch = 0;
    let mode = 'source', previewOnly = false, composing = false, publishing = false;
    let sourceRestored;
    let before = sourceSelection(), compositionBefore;
    let lastVisual = {anchor: 0, focus: 0};
    function say(message) { if (status) status.textContent = message; }
    const textareaText = text => text.replace(/\r\n?/g, '\n');
    function rawOffset(raw, at) {
      let index = 0, visible = 0;
      while (index < raw.length && visible < at) { index += raw[index] === '\r' && raw[index + 1] === '\n' ? 2 : 1; visible++; }
      return index;
    }
    function sourceSelection(raw = core.snapshot().sourceMarkdown) {
      if (sourceRestored && sourceRestored.value === input.value && sourceRestored.start === input.selectionStart &&
          sourceRestored.end === input.selectionEnd && sourceRestored.direction === input.selectionDirection) return {...sourceRestored.logical};
      const selected = input.selectionDirection === 'backward' ? {anchor: input.selectionEnd, focus: input.selectionStart} :
        {anchor: input.selectionStart, focus: input.selectionEnd};
      // Textareas normalize CRLF; source offsets remain in the original raw.
      if (raw !== input.value && raw.replace(/\r\n?/g, '\n') === input.value) return {anchor: rawOffset(raw, selected.anchor), focus: rawOffset(raw, selected.focus)};
      return selected;
    }
    function setSourceSelection(selection, raw = core.snapshot().sourceMarkdown) {
      const normalized = raw !== input.value && textareaText(raw) === input.value;
      const map = at => normalized ? textareaText(raw.slice(0, at)).length : at;
      input.setSelectionRange(map(Math.min(selection.anchor, selection.focus)), map(Math.max(selection.anchor, selection.focus)),
        selection.anchor > selection.focus ? 'backward' : 'forward');
      sourceRestored = {value: input.value, start: input.selectionStart, end: input.selectionEnd,
        direction: input.selectionDirection, logical: {...selection}};
    }
    function sourceCandidate() {
      const raw = core.snapshot().sourceMarkdown, normalized = textareaText(raw), next = input.value;
      if (raw === normalized || next.includes('\r')) return next;
      let start = 0, end = normalized.length, nextEnd = next.length;
      while (start < end && start < nextEnd && normalized[start] === next[start]) start++;
      while (end > start && nextEnd > start && normalized[end - 1] === next[nextEnd - 1]) { end--; nextEnd--; }
      return raw.slice(0, rawOffset(raw, start)) + next.slice(start, nextEnd) + raw.slice(rawOffset(raw, end));
    }
    function visualSelection() {
      if (projection) {
        lastVisual = projection.selection(lastVisual, core.snapshot().sourceMarkdown);
        return lastVisual;
      }
      const selection = document.getSelection();
      if (!selection || !surface.contains(selection.anchorNode) || !surface.contains(selection.focusNode)) return lastVisual;
      function offset(node, at) {
        const range = document.createRange(); range.selectNodeContents(surface); range.setEnd(node, at);
        return range.toString().length;
      }
      lastVisual = {anchor: offset(selection.anchorNode, selection.anchorOffset), focus: offset(selection.focusNode, selection.focusOffset)};
      return lastVisual;
    }
    function restoreVisual(selection) {
      lastVisual = {anchor: selection.anchor, focus: selection.focus};
      if (projection) { projection.restore(lastVisual); return; }
      if (!surface || surface.contentEditable === 'false') return;
      // All committed plain text is a single text node; empty content uses the root.
      const node = surface.firstChild || surface;
      const length = surface.textContent.length;
      document.getSelection().setBaseAndExtent(node, Math.min(lastVisual.anchor, length), node, Math.min(lastVisual.focus, length));
    }
    function captureSelection() {
      const selected = mode === 'visual' && surface ? visualSelection() : sourceSelection();
      setSourceSelection(selected);
      return selected;
    }
    function render() {
      if (composing) return;
      const project = core.project();
      if (projection && (renderedVersion !== project.version || renderedEpoch !== draftEpoch)) {
        projection.build(project, previewOnly); renderedVersion = project.version; renderedEpoch = draftEpoch;
      }
      const editable = projection ? projection.editable() : project.ranges[0].editable;
      if (surface) {
        if (!projection && (surface.textContent !== input.value || surface.childElementCount || surface.childNodes.length > 1)) surface.textContent = input.value;
        const contentEditable = !projection && editable && !previewOnly ? 'plaintext-only' : 'false';
        if (surface.contentEditable !== contentEditable) surface.contentEditable = contentEditable;
        surface.setAttribute('aria-readonly', String(!editable || previewOnly));
        surface.hidden = mode !== 'visual';
        sourceLabel.hidden = mode === 'visual';
        if (projection) projection.setReadonly(previewOnly);
      }
      buttons.forEach(button => {
        button.hidden = false;
        button.disabled = previewOnly;
        button.setAttribute('aria-pressed', String(button.dataset.editorSurface === mode));
      });
      if (projection) say(mode === 'source' ? '源码编辑：正文以源码保存。可视面有限支持标题及单层文字格式。' :
        (editable ? '有限可视编辑：仅单个文字片段内可改；公式显示源码且只读。换行、跨片段及格式修改请返回源码。' :
          '保护状态：当前没有可编辑文字片段，原始源码保留。请返回源码编辑。'));
      else if (mode === 'visual') say(editable ? '有限可视编辑：仅支持纯文本和换行；格式、公式、链接及附件请返回源码编辑。' :
        '保护状态：正文含格式、公式或未支持的字符，当前整篇只读并保留原文。请返回源码编辑。');
      else say('源码编辑：正文以源码保存。切换不改正文；可视编辑目前仅支持纯文本。');
    }
    function publish(selection, emit = true) {
      input.value = core.snapshot().sourceMarkdown;
      setSourceSelection(selection || core.snapshot().selection);
      render();
      // Draft consumers already saw this composition's candidate. Rollback or
      // a no-op ending must correct that notification without adding history.
      const correctCandidate = projection && composition?.mirroredSource !== undefined &&
        composition.mirroredSource !== input.value;
      if (emit || correctCandidate) {
        if (projection && composition) composition.mirroredSource = input.value;
        publishing = true;
        try { input.dispatchEvent(new Event('input', {bubbles: true})); } finally { publishing = false; }
      }
    }
    function canCommand() {
      if (mode === 'source' && !previewOnly && !composing) return true;
      say('此操作需要源码编辑。请先返回源码；公式暂存和正文仍保留。');
      return false;
    }
    function replaceRange(text, start = input.selectionStart, end = input.selectionEnd, selection, expectedVersion) {
      if (!canCommand()) return false;
      const previous = sourceSelection(), state = core.snapshot();
      const normalized = state.sourceMarkdown !== input.value && textareaText(state.sourceMarkdown) === input.value;
      if (normalized) {
        if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start < 0 || end < start || end > input.value.length) return false;
        start = rawOffset(state.sourceMarkdown, start); end = rawOffset(state.sourceMarkdown, end);
      }
      if (typeof text !== 'string' || !Number.isSafeInteger(start) || !Number.isSafeInteger(end) ||
          start < 0 || end < start || end > state.sourceMarkdown.length ||
          !Model.isUtf16Boundary(state.sourceMarkdown, start) || !Model.isUtf16Boundary(state.sourceMarkdown, end)) return false;
      const next = state.sourceMarkdown.slice(0, start) + text + state.sourceMarkdown.slice(end);
      if (selection && normalized && (!Model.isUtf16Boundary(textareaText(next), selection.anchor) ||
          !Model.isUtf16Boundary(textareaText(next), selection.focus))) return false;
      const after = selection && normalized ? {anchor: rawOffset(next, selection.anchor), focus: rawOffset(next, selection.focus)} : selection;
      const result = core.apply(next, {before: previous, after: after || {anchor: start + text.length, focus: start + text.length},
        version: expectedVersion === undefined ? state.version : expectedVersion});
      if (!result.ok) { say('正文已变化或选区无效，未插入内容，请重新选择。'); return false; }
      publish(result.selection); input.focus(); return true;
    }
    function history(redo) {
      if (composing || previewOnly) return false;
      const result = redo ? core.redo() : core.undo();
      if (!result.ok) return false;
      publish(result.selection);
      api.focusActiveSurface();
      if (mode === 'visual') restoreVisual(result.selection);
      return true;
    }
    function rejectLeaf(message = '该输入超出单片段可视范围，未写入正文；换行或格式修改请返回源码。', selected = before) {
      pendingLeaf = null; renderedVersion = -1;
      publish(selected, false); restoreVisual(selected); say(message);
      return false;
    }
    function leafContext() {
      const state = core.snapshot(), selected = projection.selection(null, state.sourceMarkdown);
      const record = selected && projection.leafFor(selected);
      if (!record) return null;
      return {record, selected: {...selected}, version: state.version, epoch: draftEpoch, source: state.sourceMarkdown};
    }
    function commitLeaf(context, start, end, text, selected) {
      if (!context || context.epoch !== draftEpoch || context.version !== core.snapshot().version || mode !== 'visual' || previewOnly) return rejectLeaf();
      const result = core.applyLeaf({leafId: context.record.range.id, start, end,
        expected: context.source.slice(start, end), text, before: context.selected, after: selected, version: context.version});
      pendingLeaf = null;
      if (!result.ok) return rejectLeaf(undefined, context.selected);
      if (!result.changed) renderedVersion = -1;
      publish(result.changed ? result.selection : selected, result.changed);
      projection.focus(selected); restoreVisual(selected); before = sourceSelection();
      return true;
    }
    function nativeLeaf(event) {
      event.stopPropagation();
      const context = composition?.context || pendingLeaf;
      if (!context) {
        if (!projection.valid(null)) rejectLeaf();
        return;
      }
      if (context.epoch !== draftEpoch || context.version !== core.snapshot().version || !projection.valid(context.record)) {
        if (composing) { if (composition) composition.invalid = true; return; }
        rejectLeaf('可视面出现未支持的内容结构，未写入正文。请返回源码编辑。', context.selected); return;
      }
      // Only the active text leaf can supply replacement characters. Its
      // wrappers, all other leaves, and every readonly raw must remain intact.
      const {range, element} = context.record, text = element.textContent;
      const candidate = context.source.slice(0, range.start) + text + context.source.slice(range.end);
      const selected = projection.selection(context.selected, candidate);
      if (composing || event.isComposing) {
        input.value = candidate; setSourceSelection(selected, candidate);
        if (composition) composition.mirroredSource = input.value;
        publishing = true;
        try { input.dispatchEvent(new InputEvent('input', {bubbles: true, isComposing: true})); } finally { publishing = false; }
        return;
      }
      commitLeaf(context, range.start, range.end, text, selected);
    }
    function acceptNative(visual, event) {
      if (publishing) return;
      if (lateComposition && !composing) {
        if (visual) event.stopPropagation();
        if (projection) renderedVersion = -1;
        publish(lastVisual, false); if (visual) restoreVisual(lastVisual); return;
      }
      if (visual && projection) { nativeLeaf(event); return; }
      const text = visual ? surface.textContent : sourceCandidate();
      let selected = visual ? visualSelection() : sourceSelection(text);
      if (visual) event.stopPropagation();
      if (composing || event.isComposing) {
        input.value = text;
        if (visual) {
          publishing = true;
          try { input.dispatchEvent(new InputEvent('input', {bubbles: true, isComposing: true})); } finally { publishing = false; }
        }
        return;
      }
      // Browsers may leave exactly one bare BR after deleting all editable text.
      const emptyPlaceholder = visual && text === '' && surface.childNodes.length === 1 &&
        surface.firstChild.tagName === 'BR' && !surface.firstChild.hasAttributes();
      if (emptyPlaceholder) selected = {anchor: 0, focus: 0};
      if (visual && surface.childElementCount && !emptyPlaceholder) {
        publish(before); restoreVisual(before);
        say('可视面出现未支持的内容结构，未写入正文。请返回源码编辑。');
        return;
      }
      const result = core.apply(text, {origin: visual ? 'projection' : 'source', before, after: selected});
      publish(result.ok ? selected : before, visual && (!result.ok || result.changed));
      if (visual) {
        restoreVisual(result.ok ? selected : before);
        if (!result.ok) say('该输入超出纯文本可视范围，未写入正文。请返回源码编辑。');
      }
      before = sourceSelection();
    }
    function bind(element, visual) {
      element.addEventListener('beforeinput', event => {
        if (composing || event.isComposing) return;
        lateComposition = false;
        if (visual && projection) {
          const type = event.inputType || '';
          if (type === 'historyUndo' || type === 'historyRedo') {
            event.preventDefault(); history(type === 'historyRedo'); return;
          }
          before = visualSelection(); pendingLeaf = null;
          if (previewOnly || !projection.valid(null)) { event.preventDefault(); rejectLeaf(); return; }
          const context = leafContext();
          if (!context || !['insertText', 'insertReplacementText', 'deleteContentBackward', 'deleteContentForward', 'deleteByCut'].includes(type)) {
            event.preventDefault(); say('仅支持单个文字片段内编辑；换行、跨片段或格式修改请返回源码。'); return;
          }
          const start = Math.min(before.anchor, before.focus), end = Math.max(before.anchor, before.focus), range = context.record.range;
          if (start === end && ((type === 'deleteContentBackward' && start === range.start) ||
              (type === 'deleteContentForward' && end === range.end))) { event.preventDefault(); say('不能跨越只读边界，请返回源码编辑。'); return; }
          if (type === 'insertText' && typeof event.data === 'string') {
            event.preventDefault();
            commitLeaf(context, start, end, event.data, {anchor: start + event.data.length, focus: start + event.data.length}); return;
          }
          pendingLeaf = context; return;
        }
        if (visual && (previewOnly || !core.project().ranges[0].editable || event.inputType.startsWith('format') || event.inputType.startsWith('insertFrom'))) {
          event.preventDefault(); return;
        }
        if (event.inputType === 'historyUndo' || event.inputType === 'historyRedo') {
          event.preventDefault(); history(event.inputType === 'historyRedo'); return;
        }
        before = visual ? visualSelection() : sourceSelection();
        if (visual && !composing && !event.isComposing && ['insertParagraph', 'insertLineBreak'].includes(event.inputType)) {
          event.preventDefault(); insertPlain('\n');
        }
      });
      element.addEventListener('input', event => acceptNative(visual, event));
      element.addEventListener('compositionstart', () => {
        if (!visual && mode === 'visual') return; // forwarded lifecycle
        lateComposition = false;
        if (visual && projection) {
          const context = !previewOnly && projection.valid(null) ? leafContext() : null;
          composition = {context, invalid: !context}; pendingLeaf = null;
        }
        composing = true; compositionBefore = visual ? visualSelection() : sourceSelection(); before = compositionBefore;
        if (visual) input.dispatchEvent(new Event('compositionstart'));
      });
      element.addEventListener('compositionend', event => {
        if (!visual && mode === 'visual') return; // forwarded lifecycle
        if (!composing) return; // reset or a duplicate end cannot adopt stale DOM
        composing = false;
        before = compositionBefore || before;
        if (visual && projection && composition?.invalid) rejectLeaf(undefined, before);
        else acceptNative(visual, event);
        // Until a fresh beforeinput/compositionstart, late browser input must
        // only restore the committed body, including textarea mirror events.
        if (visual && projection) lateComposition = true;
        composition = null; pendingLeaf = null;
        if (visual) input.dispatchEvent(new Event('compositionend'));
      });
      element.addEventListener('keydown', event => {
        if (composing || event.isComposing || !(event.ctrlKey || event.metaKey) || event.altKey) return;
        const key = event.key.toLowerCase();
        if (key === 'z' || key === 'y') { event.preventDefault(); history(key === 'y' || event.shiftKey); }
      });
    }
    function insertPlain(text) {
      if (projection) {
        if (composing || previewOnly) return;
        before = visualSelection();
        const context = projection.valid(null) ? leafContext() : null;
        const start = Math.min(before.anchor, before.focus), end = Math.max(before.anchor, before.focus);
        commitLeaf(context, start, end, text, {anchor: start + text.length, focus: start + text.length}); return;
      }
      if (composing || previewOnly || !core.project().ranges[0].editable) return;
      before = visualSelection();
      const start = Math.min(before.anchor, before.focus), end = Math.max(before.anchor, before.focus);
      const next = input.value.slice(0, start) + text + input.value.slice(end);
      const selected = {anchor: start + text.length, focus: start + text.length};
      const result = core.apply(next, {origin: 'projection', before, after: selected});
      if (!result.ok) { say('该输入超出纯文本可视范围，未写入正文。请返回源码编辑。'); return; }
      publish(selected); restoreVisual(selected);
    }
    const api = {
      snapshot: core.snapshot, canCommand, replaceRange, captureSelection,
      undo: () => history(false), redo: () => history(true),
      getSurface: () => mode,
      getDraftEpoch: () => draftEpoch,
      isComposing: () => composing,
      focusActiveSurface() {
        if (mode === 'visual' && projection) projection.focus(sourceSelection());
        else (mode === 'visual' && surface ? surface : input).focus();
        if (mode === 'visual') restoreVisual(sourceSelection());
      },
      ownsFocus(element) { return element === input || Boolean(surface && surface.contains(element)); },
      setPreviewOnly(value) { previewOnly = value; render(); },
      setSurface(next) {
        if (!surface || composing || previewOnly || !['source', 'visual'].includes(next)) return false;
        const selected = captureSelection(); mode = next; render(); api.focusActiveSurface();
        if (mode === 'visual') restoreVisual(selected);
        form.dispatchEvent(new Event('editor-surface-change'));
        return true;
      },
      reset(text) {
        const wasComposing = composing;
        lateComposition = composing || lateComposition;
        composing = false; composition = null; pendingLeaf = null; compositionBefore = null;
        core.reset(text); draftEpoch += 1; lastVisual = {anchor: 0, focus: 0};
        if (wasComposing) {
          // End the mirrored lifecycle as well, so preview/draft consumers do
          // not remain suspended when the browser never sends its late end.
          input.value = text; input.dispatchEvent(new Event('compositionend'));
        }
        publish(lastVisual);
        if (projection) restoreVisual(lastVisual);
        say('草稿已恢复，正文撤销记录已重置。' + (mode === 'visual' ? '仅支持允许的文字片段；换行和结构修改请返回源码。' : ''));
      },
    };
    controllers.set(form, api);
    bind(input, false);
    if (surface) {
      bind(surface, true);
      surface.addEventListener('blur', () => { if (!composing) captureSelection(); });
      document.addEventListener('selectionchange', () => { if (mode === 'visual' && !composing) visualSelection(); });
      surface.addEventListener('paste', event => { event.preventDefault(); insertPlain(event.clipboardData.getData('text/plain').replace(/\r\n?/g, '\n')); });
      surface.addEventListener('drop', event => { event.preventDefault(); say('可视面暂不支持拖放，请使用纯文本粘贴或返回源码编辑。'); });
      surface.addEventListener('dragstart', event => event.preventDefault());
    }
    buttons.forEach(button => button.addEventListener('click', () => api.setSurface(button.dataset.editorSurface)));
    input.addEventListener('invalid', () => {
      previewOnly = false; mode = 'source'; if (region) region.hidden = false;
      const toggle = form.querySelector('[data-preview-toggle]');
      if (toggle && toggle.getAttribute('aria-pressed') === 'true') toggle.click();
      render(); input.focus();
    });
    form.addEventListener('submit', event => {
      if (composing) { event.preventDefault(); say('请先完成输入法组合，再提交正文。'); }
    });
    render();
    form.dispatchEvent(new Event('editor-controller-ready'));
    return api;
  }
  const api = {create, get: attach};
  if (typeof module === 'object' && module.exports) module.exports = api;
  else {
    globalThis.EditorVisual = api;
    document.querySelectorAll('[data-editor-math]').forEach(toolbar => attach(toolbar.closest('form')));
  }
})();
