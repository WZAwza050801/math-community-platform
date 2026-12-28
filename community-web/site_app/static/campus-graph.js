(() => {
  const root = document.querySelector('.kg-board');
  if (!root) return;
  const map = root.querySelector('.kg-map');
  const frame = root.querySelector('.kg-window');
  const stage = map.parentElement;
  const controls = root.querySelector('.kg-controls');
  const panel = document.querySelector('.kg-note');
  const links = Array.from(map.querySelectorAll('.kg-node'));
  const nodes = new Map(links.map(a => [a.id, a]));
  const wires = map.querySelectorAll('path');
  let scale = 1;

  // The labels establish their own height. Draw only the edges supplied by the archive.
  function layout() {
    const width = frame.clientWidth;
    if (!width) return;
    map.style.width = width + 'px';
    map.style.paddingInline = Math.round(width * .04) + 'px';
    stage.style.width = Math.ceil(width * scale) + 'px';
    stage.style.height = Math.ceil(map.offsetHeight * scale) + 'px';
    map.style.transform = 'scale(' + scale + ')';
    const stacked = map.querySelector('.kg-col-use').offsetTop > map.querySelector('.kg-col-skill').offsetTop;
    for (const line of wires) {
      const a = nodes.get(line.dataset.start);
      const b = nodes.get(line.dataset.end);
      const vertical = stacked && !a.classList.contains('kg-domain');
      const x = a.offsetLeft + a.offsetWidth * (vertical ? .5 : 1);
      const y = a.offsetTop + a.offsetHeight * (vertical ? 1 : .5);
      const u = b.offsetLeft + b.offsetWidth * (vertical ? .5 : 0);
      const v = b.offsetTop + b.offsetHeight * (vertical ? 0 : .5);
      const mid = vertical ? (y + v) / 2 : (x + u) / 2;
      const control = vertical ? [x, mid, u, mid] : [mid, y, mid, v];
      line.setAttribute('d', 'M' + [x, y] + ' C' + control + ' ' + [u, v]);
    }
  }
  controls.hidden = false;
  for (const button of controls.querySelectorAll('button')) {
    button.addEventListener('click', () => {
      const step = Number(button.dataset.zoom);
      const before = scale;
      scale = step ? Math.min(2, Math.max(.6, scale + step * .2)) : 1;
      scale = Math.round(scale * 10) / 10;
      const center = (frame.scrollLeft + frame.clientWidth / 2) * scale / before;
      layout();
      frame.scrollLeft = center - frame.clientWidth / 2;
      controls.querySelector('output').textContent = Math.round(scale * 100) + '%';
      controls.querySelector('[data-zoom="-1"]').disabled = scale <= .6;
      controls.querySelector('[data-zoom="1"]').disabled = scale >= 2;
    });
  }
  new ResizeObserver(layout).observe(map);
  window.addEventListener('resize', layout);
  layout();

  function select(link) {
    for (const a of links) {
      a.classList.remove('adjacent');
      if (a === link) a.setAttribute('aria-current', 'true');
      else a.removeAttribute('aria-current');
    }
    for (const line of wires) {
      const {start, end} = line.dataset;
      const active = start === link.id || end === link.id;
      line.classList.toggle('active', active);
      if (active) nodes.get(start === link.id ? end : start).classList.add('adjacent');
    }
    panel.querySelector('h2 a').replaceChildren(...Array.from(link.childNodes, n => n.cloneNode(true)));
    panel.querySelector('p').textContent = link.dataset.note;
    for (const a of panel.querySelectorAll('a')) a.href = link.href;
  }
  for (const link of links) {
    link.addEventListener('click', e => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button || link.hasAttribute('aria-current')) return;
      e.preventDefault();
      select(link);
      history.replaceState(null, '', '#' + link.id);
      if (panel.getBoundingClientRect().bottom > innerHeight) panel.scrollIntoView({block: 'nearest'});
    });
  }
  function restore() {
    select(nodes.get(location.hash.slice(1)) || map.querySelector('.kg-skill'));
  }
  restore();
  window.addEventListener('hashchange', restore);

  const picker = document.querySelector('.kg-switch');
  const input = picker.querySelector('input');
  const options = picker.querySelectorAll('li');
  input.parentElement.hidden = false;
  input.addEventListener('input', () => {
    const query = input.value.trim().toLowerCase();
    let count = 0;
    for (const li of options) {
      li.hidden = !(li.querySelector('small').textContent + ' ' + li.dataset.title).toLowerCase().includes(query);
      if (!li.hidden) count++;
    }
    picker.querySelector('[role=status]').textContent = count ? '共 ' + count + ' 道题' : '没有找到匹配的题目';
  });
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.isComposing) picker.querySelector('li:not([hidden]) a')?.click();
  });
  picker.addEventListener('toggle', () => { if (picker.open) input.focus(); });
  picker.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
      picker.open = false;
      picker.querySelector('summary').focus();
    }
  });
  document.addEventListener('click', e => { if (!picker.contains(e.target)) picker.open = false; });
})();
