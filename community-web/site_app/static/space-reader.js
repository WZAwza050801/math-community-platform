(() => {
  const {root, $, page, api, status} = window.SpaceSession;
  const body = $('[data-rendered]');
  const sections = $('[data-sections]');
  const people = $('[data-editors]');
  let editorKey, timer, busy = false;

  function outline() {
    for (const formula of body.querySelectorAll('.formula-inline:has(.katex)')) {
      formula.tabIndex = 0;
      formula.title = '点击查看或复制 LaTeX';
    }
    const headings = [...body.querySelectorAll('h1,h2,h3,h4')];
    $('[data-outline]').hidden = !headings.length;
    sections.replaceChildren();
    headings.forEach((heading, index) => {
      heading.id = 'section-' + (index+1);
      const link = document.createElement('a');
      link.href = '#' + heading.id;
      link.textContent = heading.innerText || '第 '+(index+1)+' 节';
      sections.append(link);
    });
    activeSection();
  }
  function activeSection() {
    const current = location.hash || '#section-1';
    for (const link of sections.children) {
      if (link.hash === current) link.setAttribute('aria-current','location');
      else link.removeAttribute('aria-current');
    }
  }
  function editors(rows) {
    const key = JSON.stringify(rows);
    if (key === editorKey) return;
    editorKey = key;
    people.replaceChildren();
    for (const row of rows) {
      const item = document.createElement('li');
      const face = document.createElement('span');
      face.className = 'ib-face';
      face.setAttribute('aria-hidden','true');
      face.textContent = Array.from(row.name)[0];
      const name = document.createElement('span');
      name.textContent = row.name;
      const handle = document.createElement('small');
      handle.textContent = '@'+row.handle;
      name.append(handle);
      item.append(face,name);
      people.append(item);
    }
    if (!rows.length) {
      const item = document.createElement('li');
      const hint = document.createElement('p');
      hint.textContent = '暂时无人编辑';
      item.append(hint);
      people.append(item);
    }
  }
  async function refresh() {
    if (busy) return;
    busy = true;
    clearTimeout(timer);
    try {
      if (document.hidden || page.hidden) return;
      const data = await api('/document/read/state?known='+root.dataset.stamp);
      if (page.hidden) return;
      editors(data.editors);
      if (data.stamp !== root.dataset.stamp) {
        body.innerHTML = data.html;
        body.hidden = !data.html;
        $('[data-empty]').hidden = Boolean(data.html);
        $('[data-export]').hidden = !data.html;
        $('[data-diverged]').hidden = !data.conflict;
        $('[data-length]').textContent = data.length+' 字';
        $('[data-edition]').textContent = !data.revision ? '尚未发布' :
          (data.matches ? '已发布为第 '+data.revision+' 版' : '共享笔记 · 第 '+data.revision+' 版');
        window.renderCommunityMath?.(body);
        outline();
        root.dataset.stamp = data.stamp;
      }
      status('实时更新 · 第 '+root.dataset.stamp.split('-')[0]+' 次编辑');
    } catch {
      status('连接中断，当前内容可能不是最新，正在重试');
    } finally {
      busy = false;
      timer = setTimeout(refresh,1800);
    }
  }
  outline();
  window.addEventListener('hashchange',activeSection);
  window.addEventListener('online',refresh);
  document.addEventListener('visibilitychange',refresh);
  refresh();
})();
