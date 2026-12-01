(() => {
  const box = document.querySelector('[data-image-upload]');
  if (!box) return;
  const form = box.closest('form');
  const input = box.querySelector('[data-image-file]');
  const id = box.querySelector('[data-image-id]');
  const status = box.querySelector('[data-image-status]');
  const retry = box.querySelector('[data-image-retry]');
  const cancel = box.querySelector('[data-image-cancel]');
  const remove = box.querySelector('[data-image-remove]');
  let intent = '';
  let busy = false;

  function display(message) {
    status.textContent = message;
    input.disabled = busy || Boolean(id.value);
    retry.hidden = busy || !input.files.length || Boolean(id.value);
    cancel.hidden = busy || !input.files.length || Boolean(id.value);
    remove.hidden = busy || !id.value;
  }

  async function send() {
    const file = input.files[0];
    if (!file || busy || id.value) return;
    if (file.type !== 'image/png' || file.size > 2 * 1024 * 1024) {
      display('请选择不超过 2 MB 的 PNG 图片。');
      return;
    }
    if (!intent) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      intent = 'image-' + Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
    }
    busy = true;
    display('正在上传图片，请稍候。');
    try {
      const response = await fetch('/api/v1/me/attachment-drafts/' + intent, {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'image/png', 'X-CSRF-Token': box.dataset.imageCsrf }, body: file
      });
      if (!response.ok) throw new Error('upload');
      const result = await response.json();
      if (!/^img-[0-9a-f]{32}$/.test(result.attachmentId)) throw new Error('response');
      id.value = result.attachmentId;
      id.dispatchEvent(new Event('change', { bubbles: true }));
      busy = false;
      display('图片已准备好，会随正文一起提交。');
    } catch (_) {
      busy = false;
      display('图片上传未确认，请重试或重新选择图片。');
    }
  }

  input.addEventListener('change', () => { intent = ''; send(); });
  retry.addEventListener('click', send);
  cancel.addEventListener('click', () => {
    if (busy) return;
    input.value = '';
    intent = '';
    display('本次不添加图片。');
  });
  remove.addEventListener('click', async () => {
    if (busy || !id.value) return;
    busy = true;
    display('正在移除图片。');
    try {
      const response = await fetch('/api/v1/me/attachment-drafts/' + encodeURIComponent(id.value), {
        method: 'DELETE', credentials: 'same-origin', headers: { 'X-CSRF-Token': box.dataset.imageCsrf }
      });
      if (!response.ok && response.status !== 404) throw new Error('remove');
      id.value = '';
      id.dispatchEvent(new Event('change', { bubbles: true }));
      input.value = '';
      intent = '';
      busy = false;
      display('图片已移除。');
    } catch (_) {
      busy = false;
      display('未能确认移除，请重试。');
    }
  });
  form.addEventListener('submit', event => {
    if (busy || (input.files.length && !id.value)) {
      event.preventDefault();
      display('请先完成图片上传，或清空图片选择。');
    }
  });
  id.addEventListener('change', () => {
    display(id.value ? '已恢复待发表图片，过期时请重新选择。' : '图片会随正文一起提交；未完成的上传在刷新后需重新选择文件。');
  });
  display(id.value ? '已选择待发表图片。' : '图片会随正文一起提交；未完成的上传在刷新后需重新选择文件。');
})();
