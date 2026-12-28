(() => {
  const form = document.querySelector('.bank-bulk');
  if (!form) return;
  const action = form.elements.action;
  const target = form.elements.target;
  const all = form.querySelector('[data-all] input');
  const boxes = [...form.querySelectorAll('[data-ops]')];
  const note = form.querySelector('[data-note]');
  all.parentElement.hidden = false;

  function refresh() {
    const assign = action.value === 'assign';
    if (target) {
      target.hidden = target.disabled = !assign;
      target.required = assign;
    }
    for (const box of boxes) {
      box.disabled = !box.dataset.ops.split(' ').includes(action.value);
      if (box.disabled) box.checked = false;
    }
    const available = boxes.filter(box => !box.disabled).length;
    const count = boxes.filter(box => box.checked).length;
    all.disabled = !available;
    all.checked = count > 0 && count === available;
    all.indeterminate = count > 0 && count < available;
    form.querySelector('[data-count]').textContent = `已选 ${count} / 可选 ${available} 题`;
    form.querySelector('button').disabled = !count || (assign && target.options.length === 1);
    note.textContent = assign ? (target.options.length === 1 ?
      '暂无已验证的审校员，请先由权限管理员分配审校员角色。' :
      '仅分配本页待认领题目。已有负责人或已送审的题目不会被覆盖。') :
      '仅选中本页可处理的送审稿。下一步逐题核对，审核通过后仍须单独批准发布。';
  }

  form.addEventListener('change', event => {
    if (event.target === all) {
      for (const box of boxes) box.checked = all.checked && !box.disabled;
    }
    if (event.target === action) {
      for (const box of boxes) box.checked = false;
    }
    refresh();
  });
  refresh();
  window.addEventListener('pageshow', refresh);
})();
