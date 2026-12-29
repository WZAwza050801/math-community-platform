(() => {
  const form = document.querySelector('.wl-actions');
  if (!form) return;
  const { action, target } = form.elements;
  const boxes = [...form.querySelectorAll('[data-owner]')];
  const all = form.querySelector('[data-all]');
  form.querySelector('.wl-picks').hidden = false;

  function refresh() {
    const op = action.value;
    for (const field of form.querySelectorAll('[data-field]')) {
      field.hidden = field.dataset.field !== op;
      const input = field.querySelector('select,input');
      if (input) {
        input.disabled = field.hidden;
        input.required = !field.hidden;
      }
    }
    for (const box of boxes) {
      const task = box.dataset;
      box.disabled = op === 'transfer' ? task.owner === target.value :
        task.eligible !== '1' || (op === 'remind' && task.remind !== '1') ||
        (op === 'clear_due' && task.scheduled !== '1');
      if (box.disabled) box.checked = false;
    }
    const available = boxes.filter(box => !box.disabled).length;
    const count = boxes.filter(box => box.checked).length;
    all.disabled = !available;
    all.checked = count > 0 && count === available;
    all.indeterminate = count > 0 && count < available;
    form.querySelector('[data-count]').textContent = `已选 ${count} / 可选 ${available} 题`;
    for (const button of form.querySelectorAll('button')) button.disabled = !count;
  }

  form.addEventListener('change', event => {
    if (event.target === all || event.target === action) {
      for (const box of boxes) box.checked = event.target === all && all.checked && !box.disabled;
    }
    refresh();
  });
  refresh();
  window.addEventListener('pageshow', refresh);
})();
