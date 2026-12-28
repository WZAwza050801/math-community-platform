window.SpaceSession = (() => {
  const root = document.querySelector('#workspace');
  const page = root.closest('[data-private-owner]');
  const $ = selector => root.querySelector(selector);
  const csrf = $('[name=csrf]').value;
  const base = root.dataset.base;
  const actor = page.dataset.privateOwner;
  const key = () => crypto.randomUUID().replaceAll('-', '');
  function status(message) { $('[data-sync]').textContent = message; }
  function warn(message) {
    $('[data-error]').hidden = !message;
    $('[data-error]').textContent = message;
  }
  function revoke() {
    page.hidden = true;
    location.replace('/account/spaces');
    throw new Error('访问权限已变化。');
  }
  async function api(path, data) {
    const options = {cache:'no-store', signal:AbortSignal.timeout(15000)};
    if (data) {
      options.method = 'POST';
      if (data instanceof FormData) {
        data.set('csrf', csrf);
        options.body = data;
      } else {
        options.headers = {'Content-Type':'application/json'};
        options.body = JSON.stringify({...data, csrf});
      }
    }
    const response = await fetch(base + path, options);
    if (response.redirected || [401,404].includes(response.status)) revoke();
    const packet = await response.json().catch(() => null);
    if (!response.ok || !packet) {
      throw Object.assign(new Error(packet?.message || packet?.error?.message || '请求失败，请重试。'), {status:response.status});
    }
    if (packet.handle && packet.handle !== actor) revoke();
    return packet;
  }
  function save(blob, name) {
    if (!blob || page.hidden) return;
    const a = document.createElement('a');
    a.download = name;
    a.href = URL.createObjectURL(blob);
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  }
  return {root, $, base, page, actor, key, status, warn, api, save};
})();
