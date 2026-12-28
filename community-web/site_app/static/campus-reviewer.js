(() => {
  const form = document.querySelector('[data-review-form]');
  if (!form) return;
  const state = document.querySelector('[data-save-state]');
  const initial = state.textContent;
  const fields = [...form.querySelectorAll('[data-private-draft-field]')];
  const checks = [...form.querySelectorAll('#confirm input')];
  const count = form.querySelector('[data-check-count]');
  const toggle = form.querySelector('[data-preview-toggle]');
  const preview = form.querySelector('#rt-preview');
  const body = form.elements.markdown;
  const title = form.elements.title;
  const submitFields = [...checks, form.elements.source, form.elements.reason];

  let renderedTitle, renderedBody;
  function showPreview(open) {
    preview.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    toggle.textContent = open ? '收起预览' : '预览排版';
    if (!open) return;
    if (renderedTitle !== title.value || renderedBody !== body.value) {
      preview.querySelector('[data-math-warning]').hidden = true;
      const heading = preview.querySelector('[data-preview-title]');
      const text = preview.querySelector('[data-preview-body]');
      heading.textContent = title.value;
      text.textContent = body.value;
      window.renderArchiveProblemMath(heading);
      window.renderArchiveProblemMath(text);
      renderedTitle = title.value;
      renderedBody = body.value;
    }
    preview.scrollIntoView({block:'nearest'});
  }
  function sync() {
    count.textContent = checks.filter(c => c.checked).length + ' / ' + checks.length;
    const dirty = form.hasAttribute('data-unsaved') || fields.some(f => f.value !== f.defaultValue);
    state.textContent = dirty ? '有未保存的修改' : initial;
    const receipt = document.querySelector('.rt-status');
    if (receipt) receipt.hidden = dirty;
    if (dirty) window.addEventListener('beforeunload', warn);
    else window.removeEventListener('beforeunload', warn);
  }
  function warn(event) {
    event.preventDefault();
    event.returnValue = true;
  }
  window.addEventListener('load', () => { toggle.hidden = !window.renderArchiveProblemMath; });
  toggle.addEventListener('click', () => showPreview(preview.hidden));
  form.addEventListener('input', event => {
    if (!preview.hidden && (event.target === body || event.target === title)) showPreview(false);
    if (submitFields.includes(event.target)) event.target.setCustomValidity('');
    sync();
  });
  form.addEventListener('submit', event => {
    if (event.submitter?.value === 'submit') {
      const missing = submitFields.find(f => f.type === 'checkbox' ? !f.checked : !f.value.trim());
      if (missing) {
        event.preventDefault();
        missing.setCustomValidity(missing.type === 'checkbox' ? '请逐项核对后送审。' : '送审前请填写此项。');
        missing.reportValidity();
        missing.setCustomValidity('');
        return;
      }
    }
    window.removeEventListener('beforeunload', warn);
  });
  sync();
  window.addEventListener('pageshow', sync);
})();
