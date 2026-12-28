(() => {
  document.querySelectorAll('[data-editor-draft]').forEach(form => {
    const input = form.elements.sourceMarkdown;
    const status = form.querySelector('[data-draft-status]');
    const restore = form.querySelector('[data-draft-restore]');
    const forget = form.querySelector('[data-draft-forget]');
    const choices = form.querySelector('[data-draft-choice]');
    const choiceLabel = form.querySelector('[data-draft-choice-label]');
    const discard = form.querySelector('[data-draft-discard]');
    const others = form.querySelector('[data-draft-others]');
    const otherCount = form.querySelector('[data-draft-other-count]');
    const otherChoices = form.querySelector('[data-draft-other-choice]');
    const otherRestore = form.querySelector('[data-draft-other-restore]');
    const otherDelete = form.querySelector('[data-draft-other-delete]');
    const owner = form.dataset.draftOwner ? ['user', form.dataset.draftOwner] : ['guest'];
    const quote = form.elements.postNumber ? form.elements.postNumber.value : '';
    const key = 'community-editor-v1:' + JSON.stringify([owner, form.getAttribute('action'), quote]);
    const snapshotPrefix = key + ':snapshot:';
    const pointerKey = key + ':current-tab';
    function newSnapshotKey() {
      let pageId;
      try {
        const bytes = new Uint8Array(16);
        window.crypto.getRandomValues(bytes);
        pageId = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
      } catch (_) { pageId = Date.now().toString(36) + '-' + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2); }
      return snapshotPrefix + pageId;
    }
    const snapshotKey = newSnapshotKey();
    // Campus quote text is always reloaded from the currently visible floor.
    const names = ['title', 'topicKind', 'problemUid', 'excerpt', 'sourceMarkdown', 'intentId', 'attachmentId', 'attachmentIdsJson', 'pendingAttachmentJson', 'mathScratch']
      .filter(name => name !== 'excerpt' || !form.dataset.freshQuote);
    if (form.hasAttribute('data-campus-draft')) names.push('researchContributionKind');
    const anonymous = form.hasAttribute('data-campus-draft') && form.elements.anonymous;
    let working = null;
    let unconfirmed = [];
    let storageAvailable = true;
    let sessionAvailable = true;
    let sessionPointer = null;
    let missingSnapshot = false;
    let canonicalAtLoad = null;
    let canonicalBlocked = false;
    let otherDrafts = [];
    let otherTimer;
    let applying = false;

    // A blur/change save or the delayed copy list can resize the draft block
    // between pointerdown and pointerup, moving the native submit target away.
    // Keep only this block's geometry stable until click activation has finished;
    // storage writes, native validation and submit guards still run normally.
    const draftBox = status.closest('.editor-draft');
    let releaseLayout = null;
    let releaseTimer;
    let submitPointer = null;
    function restoreSubmitLayout() {
      clearTimeout(releaseTimer);
      if (releaseLayout) releaseLayout();
      releaseLayout = null;
      submitPointer = null;
    }
    function finishSubmitPointer(event) {
      if (!releaseLayout || (event.pointerId !== undefined && event.pointerId !== submitPointer)) return;
      clearTimeout(releaseTimer);
      releaseTimer = setTimeout(restoreSubmitLayout, 0);
    }
    form.addEventListener('pointerdown', event => {
      const button = event.target.closest('button, input');
      if (!draftBox || !event.isPrimary || event.button !== 0 || !button ||
          button.form !== form || button.type !== 'submit' || button.matches(':disabled')) return;
      clearTimeout(releaseTimer);
      if (releaseLayout) releaseLayout();
      const height = draftBox.getBoundingClientRect().height;
      const properties = ['height', 'box-sizing', 'overflow'];
      const previous = properties.map(name => [name, draftBox.style.getPropertyValue(name), draftBox.style.getPropertyPriority(name)]);
      releaseLayout = () => previous.forEach(([name, value, priority]) => {
        if (value) draftBox.style.setProperty(name, value, priority);
        else draftBox.style.removeProperty(name);
      });
      submitPointer = event.pointerId;
      draftBox.style.boxSizing = 'border-box';
      draftBox.style.height = height + 'px';
      draftBox.style.overflow = 'hidden';
    }, true);
    document.addEventListener('pointerup', finishSubmitPointer, true);
    document.addEventListener('pointercancel', finishSubmitPointer, true);
    document.addEventListener('click', event => {
      if (!releaseLayout || (event.pointerId !== undefined && event.pointerId !== submitPointer)) return;
      // The click target is now fixed. Restore before native submission can
      // suspend timers, including a 204 response that leaves this page open.
      queueMicrotask(restoreSubmitLayout);
    }, true);
    window.addEventListener('blur', finishSubmitPointer);

    function validFields(value) {
      return value && typeof value === 'object' && typeof value.sourceMarkdown === 'string' &&
        (value.mathScratch === undefined || typeof value.mathScratch === 'string');
    }

    function parseStored(raw) {
      if (raw === null) return null;
      const saved = JSON.parse(raw);
      if (saved === null) return null;
      if (typeof saved !== 'object' || Array.isArray(saved) ||
          (saved.fields != null && !validFields(saved.fields)) ||
          (saved.unconfirmed !== undefined && (!Array.isArray(saved.unconfirmed) ||
            saved.unconfirmed.some(item => !item || !validFields(item.fields)))) ||
          (!validFields(saved.fields) && !Array.isArray(saved.unconfirmed))) throw new Error('invalid');
      return saved;
    }

    try { sessionPointer = sessionStorage.getItem(pointerKey); }
    catch (_) { sessionAvailable = false; }

    try {
      canonicalAtLoad = localStorage.getItem(key);
      try { parseStored(canonicalAtLoad); } catch (_) { canonicalBlocked = true; }
      let raw = null;
      if (sessionPointer === '!empty') {
        raw = null;
      } else if (sessionPointer) {
        if (!sessionPointer.startsWith(snapshotPrefix)) missingSnapshot = true;
        else {
          raw = localStorage.getItem(sessionPointer);
          if (raw === null) missingSnapshot = true;
        }
      } else raw = canonicalAtLoad;
      try {
        const stored = parseStored(raw);
        if (stored) {
          if (stored.submitted && validFields(stored.fields)) unconfirmed.push({ fields: stored.fields });
          else if (validFields(stored.fields)) working = stored.fields;
          if (stored.unconfirmed !== undefined) unconfirmed.push(...stored.unconfirmed);
        }
      } catch (_) {
        working = null;
        unconfirmed = [];
        missingSnapshot = true;
      }
    } catch (_) { storageAvailable = false; }

    function currentFields() {
      const fields = {};
      names.forEach(name => { if (form.elements[name]) fields[name] = form.elements[name].value; });
      if (anonymous) fields.anonymous = anonymous.checked;
      return fields;
    }
    const initialFields = currentFields();

    function hasContent(fields) {
      return Boolean((fields.sourceMarkdown || '').trim() || (fields.title || '').trim() || (fields.mathScratch || '').trim() || fields.attachmentId ||
        (fields.attachmentIdsJson && fields.attachmentIdsJson !== '[]') ||
        (fields.pendingAttachmentJson && fields.pendingAttachmentJson !== '[]') ||
        ['topicKind', 'problemUid', 'excerpt'].some(name =>
          fields[name] !== undefined && fields[name] !== initialFields[name]));
    }

    function draftPreview(fields) {
      const body = fields.sourceMarkdown.replace(/\s+/g, ' ').trim();
      if (body) return body.slice(0, 32);
      const formula = (fields.mathScratch || '').replace(/\s+/g, ' ').trim();
      return formula ? '未插入公式：' + formula.slice(0, 24) : '空正文';
    }

    function updateOtherChoices() {
      if (!storageAvailable) return;
      const selected = otherChoices.selectedIndex >= 0 ? otherDrafts[otherChoices.selectedIndex] : null;
      const noSelection = otherDrafts.length > 0 && otherChoices.selectedIndex < 0;
      const own = new Set();
      if (working) own.add('editing:' + JSON.stringify(working));
      unconfirmed.forEach(draft => own.add('pending:' + JSON.stringify(draft.fields)));
      const candidates = [];
      try {
        for (let i = -1; i < localStorage.length; i += 1) {
          const snapshot = i < 0 ? key : localStorage.key(i);
          if (!snapshot || (snapshot !== key && !snapshot.startsWith(snapshotPrefix)) || snapshot === snapshotKey) continue;
          let saved;
          try { saved = JSON.parse(localStorage.getItem(snapshot)); } catch (_) { continue; }
          if (!saved || typeof saved !== 'object') continue;
          if (validFields(saved.fields)) candidates.push({key: snapshot, fields: saved.fields,
            submitted: saved.submitted === true, updatedAt: Number(saved.updatedAt) || 0});
          if (Array.isArray(saved.unconfirmed)) saved.unconfirmed.forEach(draft => {
            if (draft && validFields(draft.fields)) candidates.push({key: snapshot, fields: draft.fields,
              submitted: true, updatedAt: Number(saved.updatedAt) || 0});
          });
        }
      } catch (_) { return; }
      candidates.sort((a, b) => b.updatedAt - a.updatedAt || (a.key === key ? 1 : b.key === key ? -1 : 0));
      otherDrafts = candidates.filter(draft => {
        const signature = (draft.submitted ? 'pending:' : 'editing:') + JSON.stringify(draft.fields);
        if (own.has(signature)) return false;
        own.add(signature);
        return true;
      });
      otherChoices.replaceChildren();
      otherDrafts.forEach((draft, index) => {
        const option = document.createElement('option');
        option.value = String(index);
        option.textContent = (draft.submitted ? '提交待确认 · ' : '编辑中 · ') + draftPreview(draft.fields);
        otherChoices.append(option);
      });
      if (selected) {
        const previous = otherDrafts.findIndex(draft => draft.key === selected.key && draft.submitted === selected.submitted &&
          JSON.stringify(draft.fields) === JSON.stringify(selected.fields));
        if (previous >= 0) otherChoices.value = String(previous);
        else otherChoices.selectedIndex = -1;
      } else if (noSelection) otherChoices.selectedIndex = -1;
      otherCount.textContent = String(otherDrafts.length);
      others.hidden = otherDrafts.length === 0;
    }

    function scheduleOtherChoices() {
      clearTimeout(otherTimer);
      otherTimer = setTimeout(updateOtherChoices, 150);
    }

    function archiveBeforeReplace(current, replacement) {
      if (!hasContent(current) || JSON.stringify(current) === JSON.stringify(replacement)) return true;
      try {
        const archiveKey = newSnapshotKey();
        if (localStorage.getItem(archiveKey) !== null) throw new Error('snapshot collision');
        localStorage.setItem(archiveKey, JSON.stringify({fields: current, submitted: false, unconfirmed: [],
          writer: archiveKey, updatedAt: Date.now()}));
        scheduleOtherChoices();
        return true;
      } catch (_) {
        status.textContent = '无法保留当前编辑内容，请先复制后再恢复其他草稿。';
        return false;
      }
    }

    function currentOtherDraft() {
      const index = otherChoices.selectedIndex;
      if (index < 0) return null;
      const draft = otherDrafts[index];
      if (!draft) return null;
      try {
        const raw = localStorage.getItem(draft.key);
        const saved = JSON.parse(raw || 'null');
        const fields = JSON.stringify(draft.fields);
        const matchesEditing = saved && validFields(saved.fields) && saved.submitted !== true && !draft.submitted &&
          JSON.stringify(saved.fields) === fields;
        const matchesPending = saved && draft.submitted &&
          ((saved.submitted === true && validFields(saved.fields) && JSON.stringify(saved.fields) === fields) ||
           (Array.isArray(saved.unconfirmed) && saved.unconfirmed.some(item => item && validFields(item.fields) &&
             JSON.stringify(item.fields) === fields)));
        if (matchesEditing || matchesPending) return {draft, raw};
      } catch (_) { /* a missing or changed copy must not replace the editor */ }
      updateOtherChoices();
      otherChoices.selectedIndex = -1;
      status.textContent = '所选本机副本已变化，请重新选择。';
      return null;
    }

    function updateChoices() {
      const selected = Number(choices.value) || 0;
      choices.replaceChildren();
      unconfirmed.forEach((draft, index) => {
        const option = document.createElement('option');
        option.value = String(index);
        option.textContent = (index + 1) + ' · ' + draftPreview(draft.fields);
        choices.append(option);
      });
      if (unconfirmed.length) choices.value = String(Math.min(selected, unconfirmed.length - 1));
      choiceLabel.hidden = unconfirmed.length < 2;
      restore.hidden = unconfirmed.length === 0;
      forget.hidden = unconfirmed.length === 0;
      discard.hidden = !working && unconfirmed.length === 0;
    }

    function persist() {
      if (!storageAvailable) return false;
      try {
        if (!working && !unconfirmed.length) {
          const current = localStorage.getItem(key);
          let saved = null;
          try { saved = JSON.parse(current || 'null'); } catch (_) { /* preserve an unrecognised record */ }
          if (saved && (saved.writer === snapshotKey || (!saved.writer && current === canonicalAtLoad))) localStorage.removeItem(key);
          localStorage.removeItem(snapshotKey);
          if (sessionAvailable) {
            try { sessionStorage.setItem(pointerKey, '!empty'); sessionPointer = '!empty'; }
            catch (_) { sessionAvailable = false; }
          }
        } else {
          const raw = JSON.stringify({ fields: working, submitted: false, unconfirmed,
            writer: snapshotKey, updatedAt: Date.now() });
          try { parseStored(localStorage.getItem(key)); canonicalBlocked = false; }
          catch (_) { canonicalBlocked = true; }
          if (!canonicalBlocked) localStorage.setItem(key, raw);
          localStorage.setItem(snapshotKey, raw);
          if (sessionAvailable) {
            try { sessionStorage.setItem(pointerKey, snapshotKey); sessionPointer = snapshotKey; }
            catch (_) { sessionAvailable = false; }
          }
        }
        updateChoices();
        scheduleOtherChoices();
        return true;
      } catch (_) {
        storageAvailable = false;
        status.textContent = '无法保存本机草稿，请另行复制正文。';
        return false;
      }
    }

    function save(submitted) {
      if (!storageAvailable || applying) return false;
      const fields = currentFields();
      if (submitted) {
        const serialized = JSON.stringify(fields);
        if (!unconfirmed.some(draft => JSON.stringify(draft.fields) === serialized)) unconfirmed.push({ fields });
        working = null;
      } else {
        working = fields;
      }
      const saved = persist();
      if (saved) status.textContent = canonicalBlocked
        ? (!sessionAvailable ? '旧记录无法读取，且无法区分标签页；请从其他本机草稿中核对。'
          : '旧记录无法读取；当前草稿已保存在本机副本中。')
        : !sessionAvailable ? '本机副本已保存；无法区分标签页，刷新后可从其他本机草稿中查找。'
        : submitted ? '提交结果未确认前，草稿会保留在本机。'
          : unconfirmed.length ? '当前草稿已保存；另有提交结果待确认的草稿。' : '草稿已保存在当前浏览器中。';
      return saved;
    }

    function applyFields(fields) {
      applying = true;
      try {
        names.forEach(name => {
          if (!form.elements[name]) return;
          if (typeof fields[name] === 'string') form.elements[name].value = fields[name];
          else if (name === 'pendingAttachmentJson') form.elements[name].value = '[]';
          else if (name === 'mathScratch') form.elements[name].value = '';
        });
        if (anonymous && typeof fields.anonymous === 'boolean') anonymous.checked = fields.anonymous;
        if (form.elements.attachmentId) form.elements.attachmentId.dispatchEvent(new Event('change', { bubbles: true }));
        if (form.elements.attachmentIdsJson) form.elements.attachmentIdsJson.dispatchEvent(new Event('change', { bubbles: true }));
        if (form.elements.pendingAttachmentJson) form.elements.pendingAttachmentJson.dispatchEvent(new Event('change', { bubbles: true }));
        if (form.elements.mathScratch) form.elements.mathScratch.dispatchEvent(new Event('change', { bubbles: true }));
        const editor = window.EditorVisual?.get(form);
        if (editor) editor.reset(input.value);
        else input.dispatchEvent(new Event('input', { bubbles: true }));
      } finally { applying = false; }
    }

    async function checkReceipt(draft) {
      const action = form.getAttribute('action');
      const reply = /^\/discussions\/(\d+)\/reply$/.exec(action);
      const kind = reply ? 'reply' : /^\/communities\/[^/]+\/compose$/.test(action) ? 'topic' : '';
      const intent = draft.fields.intentId;
      if (!kind || owner[0] !== 'user' || typeof intent !== 'string' || !intent) return;
      try {
        const response = await fetch('/api/v1/me/submissions/' + kind + '/' + encodeURIComponent(intent), {
          credentials: 'same-origin', cache: 'no-store'
        });
        if (!response.ok) return;
        const receipt = await response.json();
        if (!unconfirmed.includes(draft) || input.value || unconfirmed[Number(choices.value) || 0] !== draft) return;
        const prefix = (canonicalBlocked ? '本机旧记录无法读取。' : '') +
          (sessionAvailable ? '' : '无法区分标签页。');
        if (!receipt.found) {
          status.textContent = prefix + '暂未查到提交记录，本机草稿仍保留；恢复后请核对再重试。';
        } else if (receipt.kind === kind && (!reply || String(receipt.topicId) === reply[1])) {
          const state = receipt.state === 'published' ? '已公开' : receipt.state === 'pending' ? '待审核' : '状态可能已变更';
          status.textContent = prefix + '找到同一提交标识的记录（' + state + '）。本机草稿仍保留，请到个人投稿核对后再决定是否恢复。';
        }
      } catch (_) { /* A failed lookup must never erase or overwrite local drafts. */ }
    }

    if (!storageAvailable) {
      status.textContent = '无法读取本机草稿，请另行复制正文。';
    } else {
      status.textContent = missingSnapshot
        ? '当前标签页的草稿副本不可用，请检查其他本机草稿。'
        : !sessionAvailable ? '无法区分标签页草稿，编辑后可从其他本机草稿中查找。'
          : '编辑内容会尝试保存在当前浏览器中。';
      updateChoices();
      updateOtherChoices();
      if (!input.value && working) {
        applyFields(working);
        status.textContent = unconfirmed.length ? '已恢复当前草稿；另有提交结果待确认的草稿。' : '已恢复本机草稿，请核对后再提交。';
      } else if (!input.value && unconfirmed.length) {
        status.textContent = '有提交结果待确认的草稿。请先检查是否已发表，再决定是否恢复。';
        void checkReceipt(unconfirmed[0]);
      } else if (input.value && form.elements.mathScratch) {
        const candidates = [working, ...unconfirmed.map(draft => draft.fields)].filter(fields => fields &&
          fields.sourceMarkdown === input.value && fields.intentId === form.elements.intentId.value &&
          typeof fields.mathScratch === 'string');
        const values = [...new Set(candidates.map(fields => fields.mathScratch))];
        if (values.length === 1) {
          form.elements.mathScratch.value = values[0];
          form.elements.mathScratch.dispatchEvent(new Event('change', { bubbles: true }));
        } else if (values.length > 1) {
          status.textContent = '有多个待确认草稿，请核对并恢复需要的公式。';
        }
      }
      if (!sessionAvailable) status.textContent = unconfirmed.length
        ? '无法区分标签页；有提交待确认草稿，请先核对发表状态。'
        : '无法区分标签页草稿；刷新后可从其他本机草稿中查找。';
      else if (canonicalBlocked && !missingSnapshot) status.textContent = '本机旧记录无法读取；当前草稿可从本机副本中核对。';
    }
    restore.addEventListener('click', () => {
      if (!storageAvailable) {
        status.textContent = '本机存储不可用，当前内容可能未保存；请先复制后再切换草稿。';
        return;
      }
      const draft = unconfirmed[Number(choices.value) || 0];
      if (!draft) return;
      if (form.dataset.fileUploading === 'true') {
        status.textContent = '请先等待当前附件上传完成，再切换草稿。';
        return;
      }
      const current = currentFields();
      if (hasContent(current) && JSON.stringify(current) !== JSON.stringify(draft.fields) &&
          !window.confirm('恢复待确认草稿会替换当前编辑内容，并保留一份本机副本。继续吗？')) return;
      if (!archiveBeforeReplace(current, draft.fields)) return;
      applyFields(draft.fields);
      if (save(false) && sessionAvailable && !canonicalBlocked) status.textContent = '已恢复待确认草稿，请核对后再提交。';
    });
    forget.addEventListener('click', () => {
      const index = Number(choices.value) || 0;
      if (!unconfirmed[index]) return;
      if (!working && hasContent(currentFields())) working = currentFields();
      unconfirmed.splice(index, 1);
      if (persist()) status.textContent = sessionAvailable
        ? '已从当前标签页移除待确认稿；当前内容和其他副本仍在。'
        : '已移除当前待确认稿；无法区分标签页，请检查其他本机副本。';
    });
    choices.addEventListener('input', event => event.stopPropagation());
    choices.addEventListener('change', event => {
      event.stopPropagation();
      const draft = unconfirmed[Number(choices.value) || 0];
      if (draft) void checkReceipt(draft);
    });
    discard.addEventListener('click', () => {
      working = null;
      unconfirmed = [];
      if (persist()) status.textContent = sessionAvailable
        ? '当前标签页的本机草稿已删除，编辑框中的内容及其他副本仍在。'
        : '无法区分标签页，请检查其他本机副本；编辑框中的内容仍在。';
    });
    otherRestore.addEventListener('click', () => {
      if (!storageAvailable) {
        status.textContent = '本机存储不可用，当前内容可能未保存；请先复制后再切换草稿。';
        return;
      }
      const selected = currentOtherDraft();
      if (!selected) return;
      const draft = selected.draft;
      if (form.dataset.fileUploading === 'true') {
        status.textContent = '请先等待当前附件上传完成，再切换草稿。';
        return;
      }
      const current = currentFields();
      if (hasContent(current) && JSON.stringify(current) !== JSON.stringify(draft.fields) &&
          !window.confirm('恢复本机副本会替换当前编辑内容，并保留一份本机副本。继续吗？')) return;
      try {
        if (localStorage.getItem(draft.key) !== selected.raw) {
          updateOtherChoices();
          otherChoices.selectedIndex = -1;
          status.textContent = '所选本机副本已变化，请重新选择。';
          return;
        }
      } catch (_) { status.textContent = '无法读取所选本机副本。'; return; }
      if (!archiveBeforeReplace(current, draft.fields)) return;
      if (draft.submitted && !unconfirmed.some(item => JSON.stringify(item.fields) === JSON.stringify(draft.fields))) {
        unconfirmed.push({fields: draft.fields});
      }
      applyFields(draft.fields);
      if (save(false) && sessionAvailable && !canonicalBlocked) status.textContent = draft.submitted
        ? '已恢复提交待确认的本机草稿，请先核对发表状态。' : '已恢复本机草稿，请核对后再提交。';
    });
    otherDelete.addEventListener('click', () => {
      const selected = currentOtherDraft();
      if (!selected || !window.confirm('此副本可能来自另一个标签页，删除会移除其中全部草稿。确定删除吗？')) return;
      try {
        if (localStorage.getItem(selected.draft.key) !== selected.raw) {
          updateOtherChoices();
          otherChoices.selectedIndex = -1;
          status.textContent = '所选本机副本已变化，请重新选择。';
          return;
        }
        if (localStorage.getItem(key) === selected.raw) localStorage.removeItem(key);
        localStorage.removeItem(selected.draft.key);
      }
      catch (_) { status.textContent = '无法删除所选本机副本。'; return; }
      updateOtherChoices();
      status.textContent = '已删除所选本机副本，当前编辑框中的内容仍在。';
    });
    otherChoices.addEventListener('input', event => event.stopPropagation());
    otherChoices.addEventListener('change', event => event.stopPropagation());
    window.addEventListener('storage', event => {
      if (event.key === key || (event.key && event.key.startsWith(snapshotPrefix))) scheduleOtherChoices();
    });
    form.addEventListener('input', () => save(false));
    form.addEventListener('change', () => save(false));
    form.addEventListener('submit', event => {
      if (event.defaultPrevented) return;
      if (!save(true) && !window.confirm('本机草稿无法保存，提交失败或刷新后内容可能丢失。请先复制正文，仍要发表吗？')) {
        event.preventDefault();
      }
    });
  });
})();
