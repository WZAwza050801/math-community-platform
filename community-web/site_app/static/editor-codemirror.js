(() => {
  const cm = globalThis.CommunityCodeMirror;
  if (!cm) return;

  function mount(form) {
    const parent = form.querySelector('[data-editor-codemirror]');
    const input = form.querySelector('textarea[name="sourceMarkdown"]');
    if (!parent || !input) return null;

    const label = input.closest('label');
    const status = form.querySelector('[data-editor-visual-status]');
    let composing = false;
    let previewOnly = false;
    let version = 0;
    let draftEpoch = 0;

    function mirrorSelection(selection) {
      input.setSelectionRange(selection.from, selection.to,
        selection.anchor > selection.head ? 'backward' : 'forward');
    }

    function publish(state, notify) {
      const value = state.doc.toString();
      if (input.value !== value) input.value = value;
      mirrorSelection(state.selection.main);
      if (notify) input.dispatchEvent(new Event('input', {bubbles: true}));
    }

    const extensions = [
      cm.intelligence(),
      cm.history(),
      cm.keymap.of([...cm.historyKeymap, ...cm.defaultKeymap]),
      cm.markdown({addKeymap: false, completeHTMLTags: false}),
      cm.EditorView.lineWrapping,
      cm.EditorView.contentAttributes.of({
        'aria-labelledby': 'editor-source-label',
        'aria-describedby': input.getAttribute('aria-describedby'),
        'aria-required': 'true',
      }),
      cm.EditorView.updateListener.of(update => {
        if (update.docChanged) version += 1;
        if (!composing && update.docChanged) publish(update.state, true);
        else if (!composing && update.selectionSet) mirrorSelection(update.state.selection.main);
      }),
    ];
    const makeState = doc => cm.EditorState.create({doc, extensions});
    parent.hidden = false;
    let view;
    try {
      view = new cm.EditorView({state: makeState(input.value), parent});
    } catch (error) {
      parent.hidden = true;
      parent.replaceChildren();
      console.error('CodeMirror initialization failed', error);
      return null;
    }
    input.hidden = true;
    status.hidden = true;

    function say(message) {
      status.hidden = false;
      status.textContent = message;
    }

    function finishComposition() {
      if (!composing) return;
      composing = false;
      publish(view.state, true);
      input.dispatchEvent(new Event('compositionend'));
    }

    const canCommand = () => !previewOnly && !composing && !view.composing;
    function run(command) {
      if (!canCommand() || !command(view)) return false;
      view.focus();
      return true;
    }

    view.contentDOM.addEventListener('compositionstart', () => {
      composing = true;
      input.dispatchEvent(new Event('compositionstart'));
    });
    view.contentDOM.addEventListener('compositionend', () => queueMicrotask(finishComposition));
    label.addEventListener('click', event => { event.preventDefault(); view.focus(); });
    input.addEventListener('invalid', event => {
      event.preventDefault();
      if (previewOnly) form.querySelector('[data-preview-toggle]')?.click();
      say('请填写正文。');
      view.focus();
    });
    form.addEventListener('submit', event => {
      if (composing || view.composing) {
        event.preventDefault();
        say('请先完成输入法组合，再提交正文。');
      }
    });

    return {
      inputElement: view.contentDOM,
      snapshot: () => ({version}),
      getDraftEpoch: () => draftEpoch,
      getSurface: () => 'source',
      canCommand,
      ownsFocus: element => view.dom.contains(element),
      focusActiveSurface: () => view.focus(),
      setPreviewOnly(value) { previewOnly = value; },
      captureSelection() { mirrorSelection(view.state.selection.main); },
      replaceRange(text, start, end, selection, expectedVersion) {
        if (!canCommand() || (expectedVersion !== undefined && expectedVersion !== version) ||
            !Number.isInteger(start) || !Number.isInteger(end) || start < 0 || end < start || end > view.state.doc.length) return false;
        const cursor = start + text.length;
        view.dispatch({
          changes: {from: start, to: end, insert: text},
          selection: selection ? {anchor: selection.anchor, head: selection.focus} : {anchor: cursor},
          userEvent: 'input',
        });
        view.focus();
        return true;
      },
      undo: () => run(cm.undo),
      redo: () => run(cm.redo),
      reset(text) {
        const wasComposing = composing;
        composing = false;
        version += 1;
        draftEpoch += 1;
        view.setState(makeState(text));
        publish(view.state, true);
        if (wasComposing) input.dispatchEvent(new Event('compositionend'));
      },
    };
  }

  globalThis.EditorCodeMirror = {mount};
})();
