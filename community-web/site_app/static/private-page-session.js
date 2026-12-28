(() => {
  const page = document.querySelector('[data-private-owner]');
  const status = document.querySelector('[data-private-session-status]');
  if (!page || !status || !page.dataset.privateOwner) return;
  const message = status.querySelector('[data-private-session-message]');
  const retry = status.querySelector('[data-private-session-retry]');
  const reopen = status.querySelector('[data-private-session-reopen]');
  const recover = status.querySelector('[data-private-draft-recover]');
  const recovered = status.querySelector('[data-private-draft-result]');
  const recoveredItems = status.querySelector('[data-private-draft-items]');
  const identity = document.querySelector('header .account');
  const owner = page.dataset.privateOwner;
  const accessUrl = page.dataset.privateSessionCheck || '/api/v1/me/notifications/summary';
  const label = page.dataset.privateLabel;
  const draftKind = status.dataset.privateDraftKind || '申诉';
  const hiddenLabel = page.dataset.privateHiddenLabel || label;
  const privateParts = [page, ...document.querySelectorAll('[data-private-session-part]')];
  let sequence = 0, changed = false, pending;
  let initialAnchor = page.dataset.privateInitialAnchor && location.hash === `#${page.dataset.privateInitialAnchor}`;

  function hidePrivate(hidden) {
    privateParts.forEach(part => { part.hidden = hidden; });
  }

  function drafts() {
    return Array.from(page.querySelectorAll('[data-private-draft-field], form[action="/account/appeals"] textarea[name="reason"]'))
      .filter(field => field.hasAttribute('data-private-draft-field') ? field.value !== field.defaultValue : field.value.length > 0)
      .map(field => field.value);
  }
  function showRecoveryOption() {
    if (recover) recover.hidden = drafts().length === 0;
  }
  function hideRecovered() {
    if (!recovered) return;
    recovered.hidden = true;
    recoveredItems.replaceChildren();
    reopen.removeAttribute('target');
    reopen.removeAttribute('rel');
    reopen.textContent = `重新打开${label}`;
  }

  async function check() {
    if (changed) {
      ++sequence;
      const wasChecking = Boolean(pending);
      if (pending) pending.abort();
      pending = null;
      status.removeAttribute('aria-busy');
      if (wasChecking || (recovered && !recovered.hidden)) message.textContent = `请重新核对原账号以查看未提交的${draftKind}。`;
      hideRecovered();
      showRecoveryOption();
      return;
    }
    const current = ++sequence;
    if (pending) pending.abort();
    const controller = new AbortController();
    pending = controller;
    const timer = setTimeout(() => controller.abort(), 10000);
    hidePrivate(true);
    if (identity) identity.hidden = true;
    status.hidden = false;
    status.setAttribute('aria-busy', 'true');
    message.textContent = '正在核对当前账号…';
    retry.hidden = true;
    reopen.hidden = true;
    try {
      const response = await fetch(accessUrl, {
        credentials: 'same-origin', cache: 'no-store', signal: controller.signal,
      });
      if (current !== sequence) return;
      if (response.status === 401 || response.status === 403 || response.status === 404) {
        changed = true;
        message.textContent = page.dataset.privateSessionCheck ? `访问权限已变化，请重新打开${label}。` : `登录已失效，请重新打开${label}。`;
        reopen.hidden = false;
        showRecoveryOption();
        return;
      }
      if (!response.ok) throw new Error('session check failed');
      const result = await response.json();
      if (current !== sequence) return;
      if (typeof result.handle !== 'string') throw new Error('invalid session response');
      if (result.handle !== owner) {
        changed = true;
        message.textContent = `当前账号已变化，请重新打开${label}。`;
        reopen.hidden = false;
        showRecoveryOption();
        return;
      }
      hidePrivate(false);
      if (identity) identity.hidden = false;
      if (status.contains(document.activeElement)) page.querySelector('h1')?.focus();
      status.hidden = true;
      if (initialAnchor) {
        initialAnchor = false;
        const target = document.getElementById(page.dataset.privateInitialAnchor);
        if (target && page.contains(target) && location.hash === `#${target.id}`) target.scrollIntoView();
      }
    } catch (_) {
      if (current !== sequence) return;
      message.textContent = `暂时无法核对账号，${hiddenLabel}已隐藏。`;
      retry.hidden = false;
    } finally {
      clearTimeout(timer);
      if (current === sequence) { pending = null; status.removeAttribute('aria-busy'); }
    }
  }

  async function recoverDraft() {
    if (!changed || !recover || !recovered || !recoveredItems) return;
    const current = ++sequence;
    if (pending) pending.abort();
    const controller = new AbortController();
    pending = controller;
    const timer = setTimeout(() => controller.abort(), 10000);
    hideRecovered();
    recover.hidden = true;
    status.setAttribute('aria-busy', 'true');
    message.textContent = '正在核对原账号…';
    try {
      const response = await fetch(accessUrl, {
        credentials: 'same-origin', cache: 'no-store', signal: controller.signal,
      });
      if (current !== sequence) return;
      if (response.status === 401 || response.status === 403) {
        message.textContent = `登录已失效，请重新打开${label}。`;
        return;
      }
      if (!response.ok) throw new Error('session check failed');
      const result = await response.json();
      if (current !== sequence) return;
      if (typeof result.handle !== 'string') throw new Error('invalid session response');
      if (result.handle !== owner) {
        message.textContent = `当前账号已变化，请重新打开${label}。`;
        return;
      }
      const values = drafts();
      values.forEach((value, index) => {
        const fieldLabel = document.createElement('label');
        const input = document.createElement('textarea');
        fieldLabel.textContent = `未提交的${draftKind} ${index + 1}`;
        input.readOnly = true;
        input.rows = 4;
        input.value = value;
        fieldLabel.append(input);
        recoveredItems.append(fieldLabel);
      });
      if (!values.length) {
        message.textContent = `没有可找回的${draftKind}文字。`;
        return;
      }
      message.textContent = `原账号已核对，请复制未提交的${draftKind}文字。`;
      reopen.target = '_blank';
      reopen.rel = 'noopener';
      reopen.textContent = `重新打开${label}（新标签页）`;
      recovered.hidden = false;
      recoveredItems.querySelector('textarea')?.focus();
    } catch (_) {
      if (current !== sequence) return;
      message.textContent = `暂时无法核对原账号，${draftKind}文字仍已隐藏。`;
    } finally {
      clearTimeout(timer);
      if (current === sequence) {
        pending = null;
        status.removeAttribute('aria-busy');
        if (recovered.hidden) showRecoveryOption();
      }
    }
  }

  retry.addEventListener('click', () => { status.focus(); void check(); });
  if (recover) recover.addEventListener('click', () => { void recoverDraft(); });
  window.addEventListener('storage', event => {
    if (event.key === 'community-notification-change') void check();
  });
  window.addEventListener('pagehide', () => {
    ++sequence;
    if (pending) pending.abort();
    pending = null;
    hideRecovered();
    hidePrivate(true);
    if (identity) identity.hidden = true;
  });
  window.addEventListener('pageshow', event => { if (event.persisted) void check(); });
  window.addEventListener('focus', () => { if (!document.hidden) void check(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) void check(); });
  void check();
})();
