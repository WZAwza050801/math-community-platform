(() => {
  const root = document.querySelector('.sc[data-check]');
  const page = root.closest('[data-private-owner]');
  const error = root.querySelector('[data-error]');
  function leave() {
    page.hidden = true;
    location.replace('/account/spaces');
  }
  function warn(message) {
    error.textContent = message;
    error.hidden = false;
    error.scrollIntoView({block:'nearest'});
  }
  let busy = false;
  async function check() {
    if (document.hidden || page.hidden || busy) return;
    try {
      const res = await fetch(root.dataset.check, {cache:'no-store',signal:AbortSignal.timeout(10000)});
      if (res.redirected || [401,403,404].includes(res.status)) return leave();
      if (!res.ok || busy) return;
      const data = await res.json();
      if (data.handle !== page.dataset.privateOwner) return leave();
      if (root.dataset.revision && (String(data.revision) !== root.dataset.revision || data.state !== root.dataset.state)) {
        if (location.hash === '#plan' && data.state !== '已取消' && data.state !== '已结束') {
          warn('会议已更新，请刷新后核对再修改。');
        } else {
          location.replace(location.pathname);
        }
      }
    } catch { /* Retry when connectivity returns. */ }
  }
  setInterval(check,5000);
  window.addEventListener('online',check);
  for (const form of root.querySelectorAll('form')) {
    form.addEventListener('submit',async event => {
      event.preventDefault();
      if (busy) return;
      const data = new FormData(form);
      const button = event.submitter;
      if (button?.name) data.set(button.name,button.value);
      busy = true;
      error.hidden = true;
      try {
        const res = await fetch(form.getAttribute('action'),{method:'POST',body:data,
          headers:{Accept:'application/json'},signal:AbortSignal.timeout(15000)});
        if (res.redirected || [401,404].includes(res.status)) return leave();
        const result = await res.json().catch(()=>null);
        if (!res.ok || !result?.location) {
          warn(result?.message || '操作未完成，请刷新后核对。');
        } else {
          location.assign(result.location);
        }
      } catch {
        warn('连接中断，请刷新日程核对后再试。');
      } finally { busy = false; }
    });
  }
})();
