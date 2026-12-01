(() => {
  const forms = document.querySelectorAll('[data-auth-form]');
  const reset = form => {
    const button = form.querySelector('button[type="submit"]');
    if (button) button.disabled = false;
    const status = form.querySelector('[data-auth-status]');
    if (status) status.textContent = '';
    delete form.dataset.pendingSubmit;
  };
  window.addEventListener('pageshow', () => forms.forEach(reset));
  forms.forEach(form => form.addEventListener('submit', event => {
    if (form.dataset.pendingSubmit) { event.preventDefault(); return; }
    if (!navigator.onLine) {
      event.preventDefault();
      const status = form.querySelector('[data-auth-status]');
      if (status) status.textContent = '网络未连接，请检查连接后重试。';
      return;
    }
    form.dataset.pendingSubmit = '1';
    const button = form.querySelector('button[type="submit"]');
    if (button) button.disabled = true;
    const status = form.querySelector('[data-auth-status]');
    if (status) status.textContent = form.dataset.pending || '正在提交…';
    window.setTimeout(() => {
      if (form.dataset.pendingSubmit && status) status.textContent = '请求仍在进行；如网络中断，请先检查账号状态再重试。';
    }, 15000);
  }));
})();
