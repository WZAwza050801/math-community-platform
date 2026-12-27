(() => {
  const room = document.querySelector('[data-room]');
  if (!room) return;
  const page = room.closest('[data-private-owner]');
  const kind = page.querySelector('[data-entry-kind]');
  const paper = page.querySelector('[data-entry-paper]');
  if (paper) {
    const sync = () => { paper.hidden = kind.value !== 'paper'; };
    kind.addEventListener('change', sync);
    sync();
  }
  let pending = false;
  async function check() {
    if (page.hidden || document.hidden || pending) return;
    pending = true;
    try {
      const response = await fetch(page.dataset.privateSessionCheck, {cache:'no-store', credentials:'same-origin'});
      if (response.redirected || [401,403,404].includes(response.status)) {
        page.hidden = true;
        location.replace('/account/spaces');
        return;
      }
      if (!response.ok) return;
      const data = await response.json();
      if (data.handle !== page.dataset.privateOwner) {
        page.hidden = true;
        location.replace('/account/spaces');
      } else if (String(data.revision) !== room.dataset.revision || (data.latest && data.latest > Number(room.dataset.latest))) {
        room.querySelector('[data-room-update]').hidden = false;
      }
    } catch { /* The existing private-session guard checks again on focus. */ }
    finally { pending = false; }
  }
  setInterval(check, 8000);
})();