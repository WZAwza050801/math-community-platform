(() => {
  const root = document.querySelector('.sf[data-check]');
  const page = root.closest('[data-private-owner]');
  const error = root.querySelector('[data-error]');
  function leave() {
    page.hidden = true;
    location.replace('/account/spaces');
  }
  let checking = false;
  async function check() {
    if (document.hidden || page.hidden || checking) return;
    checking = true;
    try {
      const res = await fetch(root.dataset.check, {cache:'no-store',signal:AbortSignal.timeout(10000)});
      if (res.redirected || [401,403,404].includes(res.status)) return leave();
      if (res.ok && (await res.json()).handle !== page.dataset.privateOwner) leave();
    } catch { /* The next check retries on transient connection failures. */ }
    finally { checking = false; }
  }
  setInterval(check,5000);
  window.addEventListener('online',check);
  for (const form of root.querySelectorAll('[data-file-form]')) {
    form.addEventListener('submit',async event => {
      event.preventDefault();
      const button = form.querySelector('[type=submit]');
      if (button.disabled) return;
      const label = button.textContent;
      button.disabled = true;
      button.textContent = form.elements.file ? '上传中…' : '处理中…';
      error.hidden = true;
      try {
        if (form.elements.file?.files[0]?.size > 20*1024*1024) throw new Error('单个文件不能超过 20 MB。');
        const res = await fetch(form.getAttribute('action'),{method:'POST',body:new FormData(form),
          headers:{Accept:'application/json'},signal:AbortSignal.timeout(120000)});
        if (res.redirected || [401,404].includes(res.status)) return leave();
        const data = await res.json().catch(()=>null);
        if (!res.ok || !data?.location) throw new Error(data?.message || '未完成操作，请刷新后核对文件。');
        location.assign(data.location);
      } catch (e) {
        error.textContent = e.name === 'Error' ? e.message : '连接中断，请刷新文件列表核对后再试。';
        error.hidden = false;
        error.scrollIntoView({block:'nearest'});
        button.textContent = label;
        button.disabled = false;
      }
    });
  }
  const source = root.querySelector('[data-source]');
  if (source) {
    source.hidden = false;
    source.onclick = () => {
      const original = root.querySelector('[data-original]');
      original.hidden = !original.hidden;
      root.querySelector('[data-rendered]').hidden = !original.hidden;
      source.setAttribute('aria-pressed',String(!original.hidden));
      source.textContent = original.hidden ? '查看源码' : '查看排版';
    };
  }
  const zoom = root.querySelector('[data-zoom]');
  if (zoom) {
    zoom.hidden = false;
    let value = 100;
    const minus = zoom.querySelector('[data-minus]'), plus = zoom.querySelector('[data-plus]');
    function scale(percent) {
      value = percent;
      root.querySelector('.sf-image img').style.width = percent+'%';
      zoom.querySelector('[data-size]').textContent = percent+'%';
      minus.disabled = value <= 50;
      plus.disabled = value >= 300;
    }
    plus.onclick = () => scale(value+25);
    minus.onclick = () => scale(value-25);
    zoom.querySelector('[data-fit]').onclick = () => scale(100);
  }
})();
