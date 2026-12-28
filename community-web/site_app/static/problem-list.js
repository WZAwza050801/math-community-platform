(() => {
  const field = document.getElementById('catalog-field');
  const subfield = document.getElementById('catalog-subfield');
  if (field && subfield) {
    field.addEventListener('change', () => {
      subfield.value = '';
      subfield.disabled = !field.value;
      for (const option of subfield.querySelectorAll('option[data-field]')) {
        option.hidden = option.dataset.field !== field.value;
        option.disabled = option.hidden;
      }
    });
  }

  const size = document.getElementById('catalog-size');
  if (size) size.addEventListener('change', () => size.form.requestSubmit());

  const pager = document.querySelector('[data-problem-pagination]');
  const list = document.querySelector('[data-problem-list]');
  if (!pager || !list) return;
  const button = pager.querySelector('button');
  const status = pager.querySelector('[role="status"]');
  let expired = false;
  button.addEventListener('click', async () => {
    if (expired) { window.location.reload(); return; }
    button.disabled = true;
    status.textContent = '正在加载…';
    try {
      const params = new URLSearchParams({ cursor: pager.dataset.nextCursor, limit: '20' });
      const response = await fetch('/api/v1/problems?' + params, { credentials: 'same-origin' });
      if (response.status === 409) {
        expired = true;
        button.textContent = '刷新列表';
        status.textContent = '问题列表已变化，请刷新。';
        return;
      }
      if (!response.ok) throw new Error('load failed');
      const result = await response.json();
      if (!Array.isArray(result.items)) throw new Error('invalid response');
      for (const item of result.items) {
        const li = document.createElement('li');
        const content = document.createElement('div');
        const id = document.createElement('span');
        id.className = 'problem-list-id';
        id.textContent = item.problemUid;
        const link = document.createElement('a');
        link.href = '/problems/' + encodeURIComponent(item.problemUid);
        link.textContent = item.title;
        link.setAttribute('data-problem-math', '');
        const state = document.createElement('span');
        state.className = 'problem-list-status';
        state.textContent = item.overallStatusLabel;
        content.append(id, link);
        if (item.trialEdition) content.append(item.trialEdition.review === 'reviewed' ? ' · 人工已审' : ' · 待核对');
        li.append(content, state);
        list.append(li);
        if (window.renderArchiveProblemMath) window.renderArchiveProblemMath(link);
      }
      pager.dataset.nextCursor = result.nextCursor || '';
      status.textContent = result.nextCursor ? '已加载更多问题。' : '已显示全部问题。';
      button.hidden = !result.nextCursor;
    } catch (_) {
      status.textContent = '加载失败，请重试。';
    } finally {
      button.disabled = false;
    }
  });
})();
