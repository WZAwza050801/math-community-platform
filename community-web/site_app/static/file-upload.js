(() => {
  document.querySelectorAll('[data-image-upload]').forEach(box => {
    const form = box.closest('form');
    const input = box.querySelector('[data-file-input]');
    const stored = box.querySelector('[data-file-ids]');
    const pendingStored = box.querySelector('[data-file-pending]');
    const legacy = box.querySelector('[data-image-id]');
    const list = box.querySelector('[data-file-list]');
    const status = box.querySelector('[data-file-status]');
    const textarea = form.querySelector('textarea[name="sourceMarkdown"]');
    const editingInput = window.EditorVisual?.get(form)?.inputElement || textarea;
    const pending = [];
    let files = [];
    let invalidFiles = false;

    function readSaved() {
      try {
        const value = JSON.parse(stored.value);
        if (!Array.isArray(value) || value.length > 10 || value.some(item => !item ||
            !/^file-[0-9a-f]{32}$/.test(item.id) || typeof item.name !== 'string' ||
            typeof item.mediaType !== 'string')) throw new Error('invalid');
        files = value;
        invalidFiles = false;
      } catch (_) {
        files = [];
        invalidFiles = true;
        status.textContent = '附件列表无法恢复，请重新选择文件。';
      }
      render();
    }

    function save() {
      if (!invalidFiles) stored.value = JSON.stringify(files);
      pendingStored.value = JSON.stringify(pending.map(item => item.invalid ? { invalid: true } :
        { name: item.name, size: item.size, intent: item.intent }));
      stored.dispatchEvent(new Event('change', { bubbles: true }));
    }

    function readPending() {
      if (pending.some(item => item.busy)) return;
      let restored;
      try {
        restored = JSON.parse(pendingStored.value);
        if (!Array.isArray(restored) || restored.length > 10 || restored.some(item => !item ||
            (item.invalid !== true && (typeof item.name !== 'string' || !item.name || item.name.length > 1024 ||
             !Number.isSafeInteger(item.size) || item.size < 0 || !/^file-[0-9a-f]{32}$/.test(item.intent))))) throw new Error('invalid');
      } catch (_) {
        restored = [{ invalid: true }];
      }
      pending.splice(0, pending.length);
      for (const item of restored) {
        if (item.invalid === true) {
          if (!pending.some(value => value.invalid)) pending.push({ invalid: true });
        } else if (!pending.some(value => value.intent === item.intent)) {
          pending.push({ ...item, file: null, busy: false });
        }
      }
      if (restored.length) status.textContent = '待上传文件需要重新选择或移除，正文草稿仍在。';
      save();
    }

    function insert(item) {
      const editor = window.EditorVisual?.get(form);
      if (!editor?.canCommand()) { status.textContent = '请返回源码编辑后插入附件。'; return; }
      if (textarea.closest('[data-editor-source]')?.hidden) {
        status.textContent = '请先返回编辑，再插入附件。';
        return;
      }
      const name = item.name.replace(/[\[\]\\\r\n]/g, ' ').slice(0, 100) || '附件';
      const path = '/api/v1/attachments/' + item.id + '/content';
      const markup = (item.mediaType.startsWith('image/') ? '!' : '') + '[' + name + '](' + path + ')';
      const cursor = textarea.selectionDirection === 'backward' ? textarea.selectionStart : textarea.selectionEnd;
      if (!editor.replaceRange(markup, cursor, cursor)) status.textContent = '插入失败，请把附件链接复制到正文。';
    }

    function button(label, handler) {
      const element = document.createElement('button');
      element.type = 'button';
      element.textContent = label;
      element.addEventListener('click', handler);
      return element;
    }

    function render() {
      form.dataset.fileUploading = String(pending.some(item => item.busy));
      list.replaceChildren();
      if (invalidFiles) {
        const row = document.createElement('li');
        row.append('无法识别的已上传附件记录 ', button('移除', () => {
          invalidFiles = false;
          stored.value = '[]';
          save();
          status.textContent = '已移除无法识别的附件记录，正文草稿仍在。';
        }));
        list.append(row);
      }
      if (legacy.value) {
        const row = document.createElement('li');
        row.append('已恢复的旧版图片 ', button('移除', async () => {
          try {
            const response = await fetch('/api/v1/me/attachment-drafts/' + encodeURIComponent(legacy.value),
              { method: 'DELETE', credentials: 'same-origin', headers: { 'X-CSRF-Token': box.dataset.imageCsrf } });
            if (!response.ok && response.status !== 404) throw new Error('remove');
            legacy.value = '';
            legacy.dispatchEvent(new Event('change', { bubbles: true }));
            status.textContent = '图片已移除。';
          } catch (_) { status.textContent = '移除未确认，请重试。'; }
        }));
        list.append(row);
      }
      files.forEach(item => {
        const row = document.createElement('li');
        row.append(document.createTextNode(item.name + ' '), button('插入正文', () => insert(item)),
          button('移除', async () => {
            try {
              const response = await fetch('/api/v1/me/file-drafts/' + item.id,
                { method: 'DELETE', credentials: 'same-origin', headers: { 'X-CSRF-Token': box.dataset.imageCsrf } });
              if (!response.ok && response.status !== 404) throw new Error('remove');
              files = files.filter(file => file.id !== item.id);
              save();
              status.textContent = '附件已移除；如正文已有链接，请自行删除。';
            } catch (_) { status.textContent = '移除未确认，请重试。'; }
          }));
        list.append(row);
      });
      pending.forEach(item => {
        const row = document.createElement('li');
        if (item.invalid) {
          row.append('无法识别的待上传文件 ', button('移除', () => {
            pending.splice(pending.indexOf(item), 1);
            save();
            status.textContent = '已移除无法识别的附件记录。';
          }));
          list.append(row);
          return;
        }
        row.append(document.createTextNode(item.name + (item.busy ? ' 上传中… ' : item.file ? ' 上传失败 ' : ' 未完成 ')));
        if (!item.busy && item.file) row.append(button('重试', () => upload(item)));
        if (!item.busy) {
          const label = document.createElement('label');
          label.append('重新选择原文件 ');
          const picker = document.createElement('input');
          picker.type = 'file';
          picker.accept = input.accept;
          picker.setAttribute('aria-label', '重新选择 ' + item.name);
          picker.addEventListener('change', () => {
            const file = picker.files && picker.files[0];
            if (!file) return;
            if (file.name !== item.name || file.size !== item.size) {
              picker.value = '';
              status.textContent = '请选择原文件（名称和大小需一致），或移除这条附件记录。';
              return;
            }
            item.file = file;
            void upload(item);
          });
          label.append(picker);
          row.append(label);
        }
        if (!item.busy) row.append(button('移除', () => {
          pending.splice(pending.indexOf(item), 1);
          save();
          status.textContent = '本地待处理记录已移除，正文草稿仍在；若服务端已收到文件，暂存额度可能保留至过期。';
        }));
        list.append(row);
      });
    }

    async function upload(item) {
      if (item.busy) return;
      if (item.file.size > 20 * 1024 * 1024) {
        status.textContent = '单个文件不能超过 20 MB。';
        render();
        return;
      }
      item.busy = true;
      render();
      try {
        const response = await fetch('/api/v1/me/file-drafts/' + item.intent + '?name=' + encodeURIComponent(item.file.name), {
          method: 'POST', credentials: 'same-origin',
          headers: { 'Content-Type': 'application/octet-stream', 'X-CSRF-Token': box.dataset.imageCsrf }, body: item.file
        });
        if (!response.ok) {
          let detail = '';
          try { detail = (await response.json()).error?.message || ''; } catch (_) {}
          throw new Error(detail || '上传未完成');
        }
        const result = await response.json();
        if (!/^file-[0-9a-f]{32}$/.test(result.attachmentId) || typeof result.name !== 'string' ||
            typeof result.mediaType !== 'string') throw new Error('上传结果无法核对');
        files.push({ id: result.attachmentId, name: result.name, mediaType: result.mediaType });
        pending.splice(pending.indexOf(item), 1);
        save();
        status.textContent = '附件已上传，可插入正文；发表时会一起提交。';
      } catch (error) {
        item.busy = false;
        status.textContent = (error.message || '上传未确认') + '，可重试或移除；正文草稿仍在。';
        render();
      }
    }

    function addFiles(selected) {
      if (invalidFiles) {
        status.textContent = '请先处理无法识别的已上传附件记录。';
        return;
      }
      for (const file of selected) {
        if (files.length + pending.length + (legacy.value ? 1 : 0) >= 10) {
          status.textContent = '最多添加 10 个附件。';
          break;
        }
        const bytes = crypto.getRandomValues(new Uint8Array(16));
        const item = { file, name: file.name, size: file.size, busy: false, intent: 'file-' + Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('') };
        pending.push(item);
        save();
        void upload(item);
      }
    }
    input.addEventListener('change', () => {
      addFiles(input.files);
      input.value = '';
    });
    editingInput.addEventListener('paste', event => {
      const selected = event.clipboardData && event.clipboardData.files;
      if (!selected || !selected.length) return;
      addFiles(selected);
      if (!event.clipboardData.getData('text/plain')) event.preventDefault();
    }, true);
    editingInput.addEventListener('dragover', event => {
      if (event.dataTransfer && Array.from(event.dataTransfer.types).includes('Files')) {
        event.preventDefault();
        event.dataTransfer.dropEffect = 'copy';
      }
    }, true);
    editingInput.addEventListener('drop', event => {
      const selected = event.dataTransfer && event.dataTransfer.files;
      if (!selected || !selected.length) return;
      event.preventDefault();
      addFiles(selected);
    }, true);
    form.addEventListener('submit', event => {
      if (pending.length || invalidFiles) {
        event.preventDefault();
        status.textContent = invalidFiles ? '请先处理无法识别的已上传附件记录。' : '请先完成附件上传，或移除未上传的文件。';
      }
    });
    stored.addEventListener('change', readSaved);
    pendingStored.addEventListener('change', readPending);
    legacy.addEventListener('change', render);
    readSaved();
  });
})();
