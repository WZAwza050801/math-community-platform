(() => {
  const form = document.querySelector('.ce .editor-form');
  if (!form) return;
  const toggle = form.querySelector('[data-preview-toggle]');
  const row = form.querySelector('.ce-preview-row');
  row.append(toggle);
  row.hidden = false;

  // The shared preview controller owns the editor state. Surface errors even with the panel closed.
  const status = form.querySelector('[data-preview-status]');
  const note = row.querySelector('[data-ce-status]');
  function previewStatus() {
    const text = status.textContent;
    const warning = /暂时无法|请先填写|正在生成/.test(text) && form.elements.sourceMarkdown.value.trim();
    note.classList.toggle('ce-warning', Boolean(warning));
    note.textContent = warning ? text : '预览不会发表';
  }
  new MutationObserver(previewStatus).observe(status, {childList: true, subtree: true, characterData: true});

  const vote = form.querySelector('[data-vote]');
  if (!vote) return;
  const time = form.querySelector('.ce-quote time');
  const minutes = Math.floor((Date.now() - Date.parse(time.dateTime)) / 60000);
  time.title = time.dateTime;
  if (minutes >= 0 && minutes < 1440) {
    time.textContent = minutes < 1 ? '刚刚' : minutes < 60 ? minutes + ' 分钟前' : Math.floor(minutes / 60) + ' 小时前';
  }

  const feedback = form.querySelector('[data-vote-status]');
  vote.disabled = false;
  vote.addEventListener('click', async () => {
    const desired = vote.getAttribute('aria-pressed') !== 'true';
    vote.disabled = true;
    feedback.textContent = '';
    try {
      const response = await fetch(vote.dataset.vote, {
        method: 'POST', credentials: 'same-origin', cache: 'no-store',
        headers: {'Content-Type': 'application/json', 'X-CSRF-Token': form.elements.writeCsrf.value},
        body: JSON.stringify({desired})
      });
      if (!response.ok) throw new Error();
      const result = await response.json();
      vote.setAttribute('aria-pressed', String(result.liked));
      form.querySelector('[data-count]').textContent = result.likeCount;
    } catch {
      feedback.textContent = '未能确认赞同状态，请核对原楼或重试。';
    } finally {
      vote.disabled = false;
    }
  });
})();
