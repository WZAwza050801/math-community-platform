(() => {
  const page = document.querySelector('[data-private-owner]');
  const code = page?.querySelector('#invite [data-qr]');
  let join = page?.querySelector('#join');
  if (!code && !join) return;

  // Only update the invitation. The forwarding forms may have unsent notes.
  let checking = false;
  function stop() {
    clearInterval(interval);
    document.removeEventListener('visibilitychange', check);
  }

  async function check() {
    if (document.hidden || page.hidden || checking) return;
    checking = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8000);
    try {
      const response = await fetch(location.pathname, {
        cache: 'no-store', credentials: 'same-origin', redirect: 'manual', signal: controller.signal
      });
      if (!response.ok && response.status !== 404) return;
      const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
      const next = doc.querySelector('[data-private-owner]');
      if (document.hidden || page.hidden || next?.dataset.privateOwner !== page.dataset.privateOwner) return;
      if (join) {
        const state = next.querySelector('#join')?.dataset.joinState;
        if (state && state !== join.dataset.joinState) {
          if (join.dataset.joinState === 'pending' && state === 'apply') {
            const note = document.createElement('p');
            note.textContent = '申请已结束，请到通知中心查看审核结果。';
            note.setAttribute('role', 'status');
            next.querySelector('#join').prepend(note);
          }
          const updated = next.querySelector('#join');
          join.replaceWith(updated);
          join = updated;
          if (!['pending', 'apply', 'friend'].includes(state)) stop();
        }
        return;
      }
      if (next.querySelector('#invite [data-qr]')?.dataset.qr !== code.dataset.qr) {
        const link = document.createElement('a');
        link.href = location.pathname + '#invite';
        link.textContent = '邀请已变更或到期，刷新查看';
        page.querySelector('#invite').replaceChildren(link);
        page.querySelector('#requests').remove();
        stop();
        return;
      }
      const requests = page.querySelector('#requests');
      const fresh = next.querySelector('#requests');
      if (fresh && requests.innerHTML !== fresh.innerHTML) {
        requests.replaceChildren(...fresh.childNodes);
        page.querySelector('[data-invite-review]').replaceWith(next.querySelector('[data-invite-review]'));
      }
    } catch {
      // A temporary network loss must not discard form input.
    } finally {
      clearTimeout(timeout);
      checking = false;
    }
  }

  const interval = setInterval(check, 10000);
  document.addEventListener('visibilitychange', check);
})();
