(() => {
  'use strict';

  const prefix = 'community:correction-draft:v1:';
  const schema = 1;

  function keyFor(owner, action) {
    return prefix + encodeURIComponent(String(owner || '')) + ':' + encodeURIComponent(String(action || ''));
  }

  function safeRecord(raw, owner, action) {
    if (typeof raw !== 'string' || !raw) return null;
    try {
      const value = JSON.parse(raw);
      if (!value || value.schema !== schema || value.owner !== owner || value.action !== action) return null;
      if (typeof value.sourceMarkdown !== 'string' || typeof value.reason !== 'string') return null;
      if (value.mathScratch !== undefined && typeof value.mathScratch !== 'string') return null;
      if (value.submittedIntent !== null && typeof value.submittedIntent !== 'string') return null;
      return value;
    } catch (_) {
      return null;
    }
  }

  function receiptText(receipt) {
    if (!receipt || receipt.found !== true || receipt.kind !== 'correction') return '';
    const messages = {
      pending: '上次提交已收到，正在等待审核。',
      published: '上次提交的更正已经发布。',
      returned: '上次提交已退回，请在“我的更正”查看审核说明。',
      unavailable: '上次提交已有回执，但对应更正目前无法查看。'
    };
    return messages[receipt.state] || '上次提交已有回执，请在“我的更正”核对状态。';
  }

  function wire(form, win, doc) {
    const source = form.querySelector('[name="sourceMarkdown"]');
    const reason = form.querySelector('[name="reason"]');
    const mathScratch = form.querySelector('[name="mathScratch"]');
    const intent = form.querySelector('[name="intentId"]');
    const draftPanel = form.querySelector('[data-correction-draft-panel]');
    const status = form.querySelector('[data-correction-draft-status]');
    const actions = form.querySelector('[data-correction-draft-actions]');
    const summary = form.querySelector('[data-correction-draft-summary]');
    const restore = form.querySelector('[data-correction-draft-restore]');
    const discard = form.querySelector('[data-correction-draft-discard]');
    const receiptPanel = form.querySelector('[data-correction-receipt]');
    const receiptMessage = form.querySelector('[data-correction-receipt-message]');
    const owner = String(form.dataset.draftOwner || '');
    const action = String(form.getAttribute('action') || '');
    const key = keyFor(owner, action);
    const conflictPrefix = key + ':conflict:';
    const initialSource = source ? source.value : '';
    const initialReason = reason ? reason.value : '';
    const initialMathScratch = mathScratch ? mathScratch.value : '';
    let store = null;
    let stored = null;
    let timer = null;
    let storageWorks = true;
    let revealStored = false;
    let knownRaw = null;
    let writeKey = null;
    let conflictSequence = 0;
    let restoring = false;
    let releaseLayout = null;
    let releaseTimer = null;
    let submitPointer = null;
    let storedKey = key;

    function newConflictKey() {
      const id = win && win.crypto && typeof win.crypto.randomUUID === 'function'
        ? win.crypto.randomUUID()
        : Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);
      conflictSequence += 1;
      return conflictPrefix + id + '-' + conflictSequence;
    }

    function selectStored() {
      const candidates = [];
      const canonicalRaw = store.getItem(key);
      const canonical = safeRecord(canonicalRaw, owner, action);
      if (canonical) candidates.push({key, raw: canonicalRaw, record: canonical});
      for (let index = 0; index < store.length; index += 1) {
        const candidateKey = store.key(index);
        if (!candidateKey || !candidateKey.startsWith(conflictPrefix)) continue;
        const candidateRaw = store.getItem(candidateKey);
        const candidate = safeRecord(candidateRaw, owner, action);
        if (candidate) candidates.push({key: candidateKey, raw: candidateRaw, record: candidate});
      }
      candidates.sort((left, right) => {
        const time = String(left.record.updatedAt || '').localeCompare(String(right.record.updatedAt || ''));
        if (time) return time;
        return left.key === key ? 1 : right.key === key ? -1 : left.key.localeCompare(right.key);
      });
      const selected = candidates[candidates.length - 1] || null;
      storedKey = selected ? selected.key : key;
      knownRaw = selected ? selected.raw : null;
      stored = selected ? selected.record : null;
    }

    try {
      store = win && win.localStorage ? win.localStorage : null;
      if (!store) storageWorks = false;
      else {
        writeKey = newConflictKey();
        selectStored();
      }
      revealStored = Boolean(stored);
    } catch (_) {
      storageWorks = false;
    }

    const showStored = () => {
      if (!actions) return;
      actions.hidden = !stored || !revealStored;
      if (!stored || !summary) return;
      const submitted = stored.submittedIntent ? '，并保留了上次提交回执' : '';
      summary.textContent = '发现此账号在本楼保存的本机草稿' + submitted + '。恢复前请先核对服务器正文。';
    };

    const sayUnavailable = () => {
      if (status) status.textContent = '浏览器存储不可用；当前输入仍在本页，请在离开或提交前复制保存。';
    };

    function hasStoredRecord() {
      if (!storageWorks || !store) return false;
      try {
        if (store.getItem(storedKey) === knownRaw) return true;
        if (status) status.textContent = '本机草稿已在另一标签页变化；当前页面输入未改，请刷新后再操作。';
        return false;
      } catch (_) {
        storageWorks = false;
        sayUnavailable();
        return false;
      }
    }

    function makeRecord(submittedIntent) {
      return {
        schema,
        owner,
        action,
        sourceMarkdown: source ? source.value : '',
        reason: reason ? reason.value : '',
        mathScratch: mathScratch ? mathScratch.value : '',
        updatedAt: new Date().toISOString(),
        submittedIntent: submittedIntent === undefined ? null : submittedIntent
      };
    }

    function matchesCurrent(record) {
      return Boolean(record) && source && reason &&
        source.value === record.sourceMarkdown && reason.value === record.reason &&
        (!mathScratch || mathScratch.value === (typeof record.mathScratch === 'string' ? record.mathScratch : ''));
    }

    function currentIsInitial() {
      return source && reason && source.value === initialSource && reason.value === initialReason &&
        (!mathScratch || mathScratch.value === initialMathScratch);
    }

    function preserveCurrentBeforeRestore(target) {
      if (matchesCurrent(target) || currentIsInitial()) return true;
      const confirmed = win && typeof win.confirm === 'function' &&
        win.confirm('恢复这份草稿会替换当前页面内容。是否先把当前正文、理由和未插入公式另存为一份本机草稿？');
      if (!confirmed) {
        if (status) status.textContent = '已取消恢复；当前页面内容和本机草稿均未改变。';
        return false;
      }
      cancelScheduledSave();
      try {
        store.setItem(newConflictKey(), JSON.stringify(makeRecord(null)));
        return true;
      } catch (_) {
        storageWorks = false;
        sayUnavailable();
        return false;
      }
    }

    function save(submittedIntent) {
      if (!source || !reason || !storageWorks || !store) {
        sayUnavailable();
        return false;
      }
      const record = makeRecord(submittedIntent);
      try {
        const raw = JSON.stringify(record);
        store.setItem(writeKey, raw);
        storedKey = writeKey;
        knownRaw = raw;
        stored = record;
        revealStored = true;
        showStored();
        if (!record.submittedIntent) {
          if (receiptPanel) receiptPanel.hidden = true;
          if (receiptMessage) receiptMessage.textContent = '';
        }
        if (status) {
          status.textContent = record.submittedIntent
            ? '提交内容已暂存在本浏览器，等待页面回执确认。'
            : '正文和理由已保存到当前浏览器。';
        }
        return true;
      } catch (_) {
        storageWorks = false;
        sayUnavailable();
        return false;
      }
    }

    function cancelScheduledSave() {
      if (timer !== null && win && typeof win.clearTimeout === 'function') win.clearTimeout(timer);
      timer = null;
    }

    function scheduleSave() {
      if (!win || typeof win.setTimeout !== 'function') return save();
      cancelScheduledSave();
      timer = win.setTimeout(() => {
        timer = null;
        save();
      }, 450);
    }

    function flushScheduledSave() {
      if (timer === null) return;
      cancelScheduledSave();
      save();
    }

    function dispatchInput(field, type = 'input') {
      if (!field || typeof field.dispatchEvent !== 'function') return;
      const EventType = win && win.Event;
      if (typeof EventType === 'function') field.dispatchEvent(new EventType(type, {bubbles: true}));
    }

    function resetEditor() {
      const editor = win && win.EditorVisual && typeof win.EditorVisual.get === 'function'
        ? win.EditorVisual.get(form) : null;
      if (editor && typeof editor.reset === 'function') {
        editor.reset(source.value);
        return true;
      }
      return false;
    }

    function restoreSubmitLayout() {
      if (releaseTimer !== null && win && typeof win.clearTimeout === 'function') win.clearTimeout(releaseTimer);
      releaseTimer = null;
      if (releaseLayout) releaseLayout();
      releaseLayout = null;
      submitPointer = null;
    }

    function finishSubmitPointer(event) {
      if (!releaseLayout || (event.pointerId !== undefined && event.pointerId !== submitPointer)) return;
      if (releaseTimer !== null && win && typeof win.clearTimeout === 'function') win.clearTimeout(releaseTimer);
      if (win && typeof win.setTimeout === 'function') releaseTimer = win.setTimeout(restoreSubmitLayout, 0);
      else restoreSubmitLayout();
    }

    form.addEventListener('pointerdown', event => {
      const button = event.target && typeof event.target.closest === 'function'
        ? event.target.closest('button, input') : null;
      if (!draftPanel || !event.isPrimary || event.button !== 0 || !button ||
          button.form !== form || button.type !== 'submit' ||
          (typeof button.matches === 'function' && button.matches(':disabled'))) return;
      restoreSubmitLayout();
      const height = draftPanel.getBoundingClientRect().height;
      const properties = ['height', 'box-sizing', 'overflow'];
      const previous = properties.map(name => [name, draftPanel.style.getPropertyValue(name),
        draftPanel.style.getPropertyPriority(name)]);
      releaseLayout = () => previous.forEach(([name, value, priority]) => {
        if (value) draftPanel.style.setProperty(name, value, priority);
        else draftPanel.style.removeProperty(name);
      });
      submitPointer = event.pointerId;
      draftPanel.style.setProperty('box-sizing', 'border-box');
      draftPanel.style.setProperty('height', height + 'px');
      draftPanel.style.setProperty('overflow', 'hidden');
    }, true);
    if (doc && typeof doc.addEventListener === 'function') {
      doc.addEventListener('pointerup', finishSubmitPointer, true);
      doc.addEventListener('pointercancel', finishSubmitPointer, true);
      doc.addEventListener('click', event => {
        if (!releaseLayout || (event.pointerId !== undefined && event.pointerId !== submitPointer)) return;
        Promise.resolve().then(restoreSubmitLayout);
      }, true);
    }
    if (win && typeof win.addEventListener === 'function') win.addEventListener('blur', finishSubmitPointer);

    function scheduleDraftSave(event) {
      if (restoring) return;
      const target = event && event.target;
      const isMathField = target && typeof target.matches === 'function' && target.matches('math-field');
      if (target !== source && target !== reason && target !== mathScratch && !isMathField) return;
      scheduleSave();
    }

    form.addEventListener('input', scheduleDraftSave);
    form.addEventListener('change', scheduleDraftSave);
    if (win && typeof win.addEventListener === 'function') win.addEventListener('pagehide', flushScheduledSave);

    if (restore) {
      restore.addEventListener('click', () => {
        if (!stored || !source || !reason || !hasStoredRecord() || !preserveCurrentBeforeRestore(stored)) return;
        cancelScheduledSave();
        restoring = true;
        try {
          source.value = stored.sourceMarkdown;
          reason.value = stored.reason;
          if (mathScratch) mathScratch.value = typeof stored.mathScratch === 'string' ? stored.mathScratch : '';
          if (!resetEditor()) dispatchInput(source);
          dispatchInput(reason);
          if (mathScratch) dispatchInput(mathScratch, 'change');
        } finally {
          restoring = false;
        }
        if (status) status.textContent = '已恢复正文、理由和未插入公式；当前页面的账号、版本和提交凭据保持不变。后续编辑会另存为此标签页的独立副本。';
      });
    }

    if (discard) {
      discard.addEventListener('click', () => {
        try {
          if (!hasStoredRecord()) return;
          cancelScheduledSave();
          if (store) store.removeItem(storedKey);
          selectStored();
          revealStored = Boolean(stored);
          showStored();
          if (receiptPanel) receiptPanel.hidden = true;
          if (receiptMessage) receiptMessage.textContent = '';
          if (status) status.textContent = stored
            ? '此份本机草稿已删除，当前页面输入未改变；仍有其他本机草稿可核对。'
            : '此份本机草稿已删除，当前页面输入未改变；已无其他本机草稿。';
        } catch (_) {
          storageWorks = false;
          sayUnavailable();
        }
      });
    }

    form.addEventListener('submit', event => {
      cancelScheduledSave();
      if (event.defaultPrevented) {
        save();
        return;
      }
      const saved = save(intent ? String(intent.value || '') : null);
      const proceed = saved || (win && typeof win.confirm === 'function' &&
        win.confirm('本机草稿无法保存，提交失败或刷新后内容可能丢失。请先复制正文、理由和未插入公式，仍要提交吗？'));
      if (!proceed) {
        event.preventDefault();
        if (status) status.textContent = '本机草稿无法保存；已暂停提交，请先复制正文、理由和未插入公式。';
        return;
      }
      Promise.resolve().then(() => {
        if (event.defaultPrevented) save();
      });
    });

    showStored();
    if (!storageWorks) sayUnavailable();
    else if (stored && status) status.textContent = '发现本机草稿；为保护服务器最新正文，本页不会自动覆盖，请核对后选择是否恢复。';
    else if (status) status.textContent = '正文和理由会保存在当前浏览器，不会保存账号凭据、版本号或本次提交标识。';

    let receiptPromise = Promise.resolve(null);
    if (stored && stored.submittedIntent && win && typeof win.fetch === 'function') {
      const submittedIntent = stored.submittedIntent;
      const url = '/api/v1/me/submissions/correction/' + encodeURIComponent(submittedIntent);
      receiptPromise = win.fetch(url, {method: 'GET', credentials: 'same-origin', cache: 'no-store', headers: {'Accept': 'application/json'}})
        .then(response => response && response.ok ? response.json() : null)
        .then(receipt => {
          const sameRecord = stored && stored.submittedIntent === submittedIntent && hasStoredRecord();
          const formUnedited = sameRecord && source && reason && source.value === initialSource &&
            reason.value === initialReason && (!mathScratch || mathScratch.value === initialMathScratch);
          const sameCorrection = receipt && String(receipt.topicId) === String(form.dataset.draftTopic || '') &&
            String(receipt.postNumber) === String(form.dataset.draftPost || '');
          const message = formUnedited && sameCorrection ? receiptText(receipt) : '';
          if (!message) return receipt;
          if (receiptPanel) receiptPanel.hidden = false;
          if (receiptMessage) receiptMessage.textContent = message;
          return receipt;
        })
        .catch(() => {
          if (status && stored && stored.submittedIntent === submittedIntent && hasStoredRecord()) {
            status.textContent = '本机草稿仍在；暂时无法核对上次提交回执。';
          }
          return null;
        });
    }

    return {save, key, receiptPromise};
  }

  function start(doc, win) {
    if (!doc || typeof doc.querySelectorAll !== 'function') return [];
    const run = () => Array.from(doc.querySelectorAll('[data-correction-draft]') || []).map(form => wire(form, win, doc));
    if (doc.readyState === 'loading') {
      let controllers = [];
      doc.addEventListener('DOMContentLoaded', () => { controllers = run(); }, {once: true});
      return controllers;
    }
    return run();
  }

  const api = Object.freeze({keyFor, safeRecord, receiptText, start});
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  } else if (typeof document !== 'undefined') {
    start(document, typeof window === 'undefined' ? null : window);
  }
})();
