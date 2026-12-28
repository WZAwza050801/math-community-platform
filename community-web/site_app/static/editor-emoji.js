(() => {
  document.querySelectorAll('[data-emoji-menu]').forEach(menu => {
    const form = menu.closest('form');
    const input = form.querySelector('textarea[name="sourceMarkdown"]');
    const groups = menu.querySelector('[data-emoji-groups]');
    const grid = menu.querySelector('[data-emoji-grid]');
    const status = menu.querySelector('[data-emoji-status]');
    const credit = menu.querySelector('[data-emoji-credit]');
    let manifest, loading;

    function selectGroup(index) {
      const group = manifest.groups[index];
      groups.querySelectorAll('[role=tab]').forEach((tab, i) => {
        tab.setAttribute('aria-selected', String(i === index));
        tab.tabIndex = i === index ? 0 : -1;
      });
      grid.replaceChildren();
      let unlicensed = 0;
      group.items.forEach((item, i) => {
        if (!/^[a-z0-9-]{1,80}$/.test(item.id) || !/^[a-z0-9-]+\.(png|webp|gif)$/.test(item.file)) return;
        // W8-07：缺许可或来源时不静默丢弃素材，保留可用按钮但标出缺口，
        // 由服务端启动校验（emoji.py 缺项即 ValueError）负责拦在部署前。
        const licensed = Boolean(item.license && item.source);
        if (!licensed) unlicensed++;
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'emoji-item';
        button.setAttribute('aria-label', group.name + '：' + (item.name || item.id));
        button.title = (item.alt || item.name || item.id) + '（' + (licensed ? item.license : '许可信息缺失') + '）';
        button.tabIndex = i === 0 ? 0 : -1;
        const image = document.createElement('img');
        image.src = '/static/emoji/' + item.file;
        image.alt = '';
        image.loading = 'lazy';
        // W8-07：图片不可用时保留可读替代文字，不留空白按钮。
        const label = document.createElement('span');
        label.className = 'emoji-caption';
        label.textContent = item.name || item.id;
        image.addEventListener('error', () => {
          image.remove();
          label.className = 'emoji-fallback';
        }, { once: true });
        button.append(image, label);
        button.addEventListener('click', () => {
          const editor = window.EditorVisual?.get(form);
          if (!editor?.canCommand()) { status.textContent = '请返回源码编辑后插入表情。'; return; }
          const cursor = input.selectionDirection === 'backward' ? input.selectionStart : input.selectionEnd;
          const before = input.value.slice(0, cursor);
          let start = before.length;
          while (start > 0 && !/[\s<>，。！？；：、（）【】《》「」『』“”‘’]/.test(before[start - 1])) start--;
          const precedingUrl = /https?:\/\//i.test(before.slice(start));
          if (!editor.replaceRange((precedingUrl ? ' ' : '') + ':emoji[' + item.id + ']:', cursor, cursor)) {
            status.textContent = '插入失败，请重试。';
            return;
          }
          menu.open = false;
        });
        grid.append(button);
      });
      status.textContent = unlicensed
        ? '方向键选择表情，回车插入；本组有 ' + unlicensed + ' 项缺许可信息，请站务核对清单。'
        : '方向键选择表情，回车插入。';
    }

    async function openMenu() {
      if (manifest) return;
      if (loading) return;
      status.textContent = '正在加载表情…';
      loading = fetch('/static/emoji/manifest.json', {credentials: 'same-origin'})
        .then(response => { if (!response.ok) throw new Error('manifest'); return response.json(); });
      try {
        const data = await loading;
        if (!Array.isArray(data.groups) || !data.groups.length || data.groups.some(group => !Array.isArray(group.items))) throw new Error('manifest');
        manifest = data;
        // W8-07：署名行带上许可名称与许可链接；逐文件来源与作者在清单中登记。
        credit.replaceChildren();
        credit.append(document.createTextNode(data.credit || ''));
        if (data.license) {
          credit.append(document.createTextNode(' · 许可 ' + data.license));
        }
        if (data.licenseUrl) {
          const link = document.createElement('a');
          link.href = data.licenseUrl;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          link.textContent = '许可全文';
          credit.append(document.createTextNode(' '), link);
        }
        data.groups.forEach((group, index) => {
          const tab = document.createElement('button');
          tab.type = 'button';
          tab.setAttribute('role', 'tab');
          tab.textContent = group.name;
          tab.addEventListener('click', () => selectGroup(index));
          groups.append(tab);
        });
        selectGroup(0);
      } catch (_) {
        status.textContent = '表情加载失败，请关闭后重新打开。';
      } finally { loading = null; }
    }

    menu.addEventListener('toggle', () => { if (menu.open) void openMenu(); });
    groups.addEventListener('keydown', event => {
      if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
      const tabs = [...groups.querySelectorAll('[role=tab]')];
      const index = tabs.indexOf(event.target);
      if (index < 0 || !tabs.length) return;
      event.preventDefault();
      const next = (index + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
      selectGroup(next);
      tabs[next].focus();
    });
    grid.addEventListener('keydown', event => {
      const delta = {ArrowRight: 1, ArrowLeft: -1, ArrowDown: 4, ArrowUp: -4}[event.key];
      if (!delta) return;
      const buttons = [...grid.querySelectorAll('button')];
      const index = buttons.indexOf(event.target);
      if (index < 0 || !buttons.length) return;
      event.preventDefault();
      const next = Math.max(0, Math.min(buttons.length - 1, index + delta));
      buttons[index].tabIndex = -1;
      buttons[next].tabIndex = 0;
      buttons[next].focus();
    });
  });
})();
