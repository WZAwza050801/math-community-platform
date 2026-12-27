(() => {
  const root = document.querySelector('[data-work]');
  if (!root) return;
  const page = root.closest('[data-private-owner]');
  const status = root.querySelector('[data-status]');
  const error = root.querySelector('[data-work-error]');
  const url = root.dataset.url + '/' + root.dataset.work;

  function warn(message) {
    error.textContent = message;
    error.hidden = !message;
  }

  function revoke() {
    page.hidden = true;
    location.replace('/account/spaces');
  }

  async function request(path, options = {}) {
    const response = await fetch(path, {
      cache: 'no-store', signal: AbortSignal.timeout(12000), ...options
    });
    if (response.redirected || response.status === 401 || response.status === 404 ||
        (response.status === 403 && !options.method)) {
      revoke();
      throw new Error('请重新核对空间权限。');
    }
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw Object.assign(new Error(problem.message || problem.error?.message || '操作未完成，请刷新后再试。'),
        {status: response.status});
    }
    return response;
  }

  function verify(handle) {
    if (handle !== page.dataset.privateOwner) {
      revoke();
      throw new Error('当前账号已变化。');
    }
  }

  if (root.dataset.work === 'board') {
    setupBoard();
    return;
  }

  let filter = 'all', writing = false, polling = false;
  function applyFilter() {
    const cards = [...root.querySelectorAll('.wk-item')];
    root.querySelector('.wk-filters').hidden = !cards.length;
    root.querySelectorAll('[data-filter]').forEach(button =>
      button.setAttribute('aria-pressed', String(button.dataset.filter === filter)));
    cards.forEach(card => {
      card.hidden = filter !== 'all' && (filter === 'mine' ? card.dataset.mine !== '1' : card.dataset.state !== filter);
    });
    root.querySelector('[data-empty]').hidden = cards.some(card => !card.hidden);
  }
  root.addEventListener('click', e => {
    const button = e.target.closest('[data-filter]');
    if (!button) return;
    filter = button.dataset.filter;
    applyFilter();
  });
  applyFilter();

  const busy = () => root.querySelector('[data-items] details[open]') ||
    root.querySelector('.wk-item :focus');

  async function refresh() {
    if (writing || polling || document.hidden || page.hidden) return;
    polling = true;
    try {
      const state = await (await request(page.dataset.privateSessionCheck + '?panel=' + root.dataset.work)).json();
      verify(state.handle);
      if (String(state.stamp) === root.dataset.stamp) {
        status.textContent = '';
        return;
      }
      status.textContent = '有新进展，收起编辑区后同步';
      if (busy() || writing) return;
      const doc = new DOMParser().parseFromString(await (await request(url)).text(), 'text/html');
      const fresh = doc.querySelector('[data-work]');
      if (!fresh || busy() || writing || page.hidden) return;
      verify(fresh.closest('[data-private-owner]').dataset.privateOwner);
      const items = fresh.querySelector('[data-items]');
      root.querySelector('[data-items]').replaceWith(items);
      items.querySelectorAll('[data-problem-math]').forEach(el => window.renderArchiveProblemMath?.(el));
      root.dataset.stamp = fresh.dataset.stamp;
      applyFilter();
      status.textContent = '已同步';
    } catch {
      status.textContent = '同步暂停，正在重试';
    } finally {
      polling = false;
    }
  }
  setInterval(refresh, 6000);

  root.addEventListener('submit', async event => {
    event.preventDefault();
    if (writing || !event.submitter) return;
    const form = event.target;
    const data = new FormData(form);
    data.set('action', event.submitter.value);
    warn('');
    writing = true;
    event.submitter.disabled = true;
    try {
      const response = await request(url, {method: 'POST', headers: {'X-Work-Form':'1'}, body: data});
      const result = await response.json();
      verify(result.handle);
      history.replaceState(null, '', result.href);
      location.reload();
    } catch (exc) {
      warn(exc.status ? exc.message : '提交未确认。请先核对网络和最新进展，保留当前文字。');
      error.scrollIntoView({block: 'center'});
      event.submitter.disabled = false;
      writing = false;
    }
  });

  function setupBoard() {
    const board = root.querySelector('[data-board]');
    const svg = board.querySelector('svg');
    const layer = svg.querySelector('[data-layer]');
    const preview = svg.querySelector('[data-preview]');
    const field = board.querySelector('.wk-label input');
    const guide = board.querySelector('[data-guide]');
    const undo = board.querySelector('[data-undo]');
    const retry = board.querySelector('[data-retry]');
    const colors = {ink:'#1f2940', blue:'#255ac4', green:'#087a63', red:'#c24035'};
    const tips = {
      pen:'在网格上拖动画笔，松开后组内同步。', line:'从起点拖到终点。', oval:'沿外接矩形的对角线拖动。',
      pan:'放大后拖动查看画布，选择画笔可继续绘制。', erase:'点选要擦除的整笔或标注。', math:'输入公式后，轻点白板放置。', text:'输入文字后，轻点白板放置。'
    };
    let tool = 'pen', color = 'ink', active = null, seq = 0, syncing = false, writing = false;
    const queue = [];
    const endpoint = url + '/state';
    const csrf = board.querySelector('[name=csrf]').value;

    function math(el, text) {
      try {
        window.katex.render(text, el, {trust:false, strict:'ignore', maxExpand:250, maxSize:5, throwOnError:true});
        return true;
      } catch {
        el.textContent = text;
        return false;
      }
    }
    function sample() {
      const output = board.querySelector('[data-sample]');
      output.textContent = '';
      if (tool !== 'math' || !field.value.trim()) return true;
      if (math(output, field.value)) return true;
      output.textContent = '公式无法排版，请检查 LaTeX';
      return false;
    }
    field.addEventListener('input', sample);

    function element(tag, attrs) {
      const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
      Object.entries(attrs).forEach(([name,value]) => el.setAttribute(name, String(value)));
      return el;
    }
    function render(mark) {
      const [x,y] = mark.points[0];
      const [endX,endY] = mark.points[mark.points.length-1];
      const ink = colors[mark.color];
      const g = element('g', {});
      if (mark.id) {
        g.dataset.mark = mark.id;
        g.dataset.mine = mark.mine;
        g.dataset.erasable = mark.erasable;
      }
      if (mark.tool === 'math' || mark.tool === 'text') {
        const width = 510;
        const box = element('foreignObject', {x:Math.min(x,1070), y:Math.min(y,690), width, height:150});
        const label = document.createElement('span');
        label.className = 'wk-annotation';
        label.style.color = ink;
        if (mark.tool === 'math') math(label, mark.text);
        else label.textContent = mark.text;
        box.append(label);
        g.append(box);
      } else {
        const common = {stroke:ink, fill:'none', 'stroke-width':4, 'stroke-linecap':'round','stroke-linejoin':'round'};
        const shape = mark.tool === 'oval' ?
          element('ellipse', {...common,cx:(x+endX)/2,cy:(y+endY)/2,rx:Math.abs(x-endX)/2,ry:Math.abs(y-endY)/2}) :
          element('polyline', {...common,points:mark.points.length === 1 ? [x,y,x,y] : mark.points.flat()});
        const hit = shape.cloneNode();
        hit.setAttribute('stroke-width', 18);
        hit.setAttribute('stroke', 'transparent');
        g.append(hit,shape);
      }
      return g;
    }
    function fitLabel(g) {
      const box = g.querySelector('foreignObject');
      if (!box) return;
      const label = box.firstElementChild;
      const width = Math.min(1150, Math.max(15, label.scrollWidth + 8));
      const height = Math.min(735, Math.max(35, label.scrollHeight + 4));
      box.setAttribute('width', width);
      box.setAttribute('height', height);
      box.setAttribute('x', Math.min(Number(box.getAttribute('x')),1200-width));
      box.setAttribute('y', Math.min(Number(box.getAttribute('y')),750-height));
    }
    function updateTools() {
      undo.disabled = queue.length > 0 || !layer.querySelector('[data-mine="true"]');
      board.querySelector('[data-count]').textContent = layer.childElementCount + ' 个图形';
    }
    async function pull() {
      if (syncing || page.hidden || document.hidden) return;
      syncing = true;
      try {
        const data = await (await request(endpoint+'?since='+seq)).json();
        verify(data.handle);
        if (data.reset) layer.replaceChildren();
        for (const mark of data.marks) {
          layer.querySelector('[data-mark="'+mark.id+'"]')?.remove();
          if (!mark.gone) {
            const g = render(mark);
            layer.append(g);
            fitLabel(g);
          }
        }
        seq = data.seq;
        updateTools();
        if (!queue.length) status.textContent = '已同步';
      } catch {
        status.textContent = '连接中断，正在重试';
      } finally {
        syncing = false;
      }
    }
    async function send() {
      if (writing || !queue.length || page.hidden) return;
      writing = true;
      retry.hidden = true;
      warn('');
      while (queue.length) {
        status.textContent = '正在同步 · ' + queue.length;
        const current = queue[0];
        try {
          await request(endpoint, {method:'POST',headers:{'Content-Type':'application/json'},
            body: JSON.stringify({csrf,...current.data})});
        } catch (exc) {
          if (!exc.status || exc.status >= 500) {
            status.textContent = '还有 ' + queue.length + ' 笔未确认';
            retry.hidden = false;
            writing = false;
            return;
          }
          warn(exc.message);
        }
        current.node?.remove();
        queue.shift();
      }
      writing = false;
      await pull();
    }
    function push(data, node) {
      queue.push({data,node});
      updateTools();
      if (retry.hidden) send();
    }
    retry.addEventListener('click', send);
    function erase(g) {
      if (!g) return;
      if (g.dataset.erasable !== 'true') {
        warn('只有作者和空间创建人能擦除这笔。');
        return;
      }
      push({action:'erase',id:Number(g.dataset.mark)});
    }
    undo.addEventListener('click', () => erase([...layer.querySelectorAll('[data-mine="true"]')].pop()));
    board.querySelector('[data-zoom]').addEventListener('click', e => {
      const wide = board.querySelector('.wk-paper').classList.toggle('wk-wide');
      e.currentTarget.setAttribute('aria-pressed', wide);
      e.currentTarget.textContent = wide ? '适应屏幕' : '放大';
      if (wide) board.querySelector('[data-tool=pan]').click();
      else if (tool === 'pan') board.querySelector('[data-tool=pen]').click();
    });
    for (const key of ['color','tool']) {
      const buttons = board.querySelectorAll('[data-'+key+']');
      buttons.forEach(btn => btn.addEventListener('click', () => {
        buttons.forEach(b => b.setAttribute('aria-pressed', b === btn));
        warn('');
        if (key === 'color') {
          color = btn.dataset.color;
          return;
        }
        tool = btn.dataset.tool;
        board.querySelector('.wk-paper').classList.toggle('wk-pan',tool === 'pan');
        guide.textContent = tips[tool];
        field.parentElement.hidden = tool !== 'math' && tool !== 'text';
        if (!field.parentElement.hidden) {
          field.placeholder = tool === 'math' ? '例：x^2+y^2=1' : '填写标注';
          field.focus();
          sample();
        }
      }));
    }
    function coordinates(e) {
      const {x,y} = new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse());
      return [Math.round(Math.max(0,Math.min(1200,x))),Math.round(Math.max(0,Math.min(750,y)))];
    }
    svg.addEventListener('pointerdown', e => {
      if (active || !e.isPrimary || e.button !== 0 || page.hidden) return;
      warn('');
      if (tool === 'pan') {
        if (e.pointerType === 'mouse') {
          const paper = svg.parentElement;
          const left = paper.scrollLeft, top = paper.scrollTop;
          svg.setPointerCapture(e.pointerId);
          const pan = ev => {
            paper.scrollLeft = left + e.clientX - ev.clientX;
            paper.scrollTop = top + e.clientY - ev.clientY;
          };
          svg.addEventListener('pointermove', pan);
          svg.addEventListener('lostpointercapture', () => svg.removeEventListener('pointermove',pan), {once:true});
        }
        return;
      }
      if (tool === 'erase') {
        erase(e.target.closest('[data-mark]'));
        return;
      }
      const label = tool === 'math' || tool === 'text';
      if (label && (!field.value.trim() || !sample())) {
        warn('先填写有效的标注，再轻点白板。');
        field.focus();
        return;
      }
      const key = Array.from(crypto.getRandomValues(new Uint8Array(16)), v => v.toString(16).padStart(2,'0')).join('');
      const data = {action:'add', key, tool, color, points:[coordinates(e)], text:label ? field.value.trim() : ''};
      const node = render(data);
      preview.append(node);
      fitLabel(node);
      if (label) {
        push(data,node);
        return;
      }
      svg.setPointerCapture(e.pointerId);
      active = {pointer:e.pointerId, data,node};
    });
    function move(e) {
      if (active?.pointer !== e.pointerId) return;
      const {data, node} = active;
      const point = coordinates(e);
      if (data.tool === 'pen') {
        if (data.points.length >= 512) data.points = data.points.filter((_,i) => i%2 === 0);
        data.points.push(point);
      } else data.points[1] = point;
      const fresh = render(data);
      node.replaceWith(fresh);
      active.node = fresh;
    }
    svg.addEventListener('pointermove', move);
    svg.addEventListener('pointerup', e => {
      if (active?.pointer !== e.pointerId) return;
      move(e);
      const {data,node} = active;
      active = null;
      push(data,node);
    });
    svg.addEventListener('lostpointercapture', e => {
      if (active?.pointer !== e.pointerId) return;
      active.node.remove();
      active = null;
    });
    window.addEventListener('beforeunload', e => {
      if (queue.length && !page.hidden) { e.preventDefault(); e.returnValue = true; }
    });
    setInterval(pull, 1800);
    pull();
  }
})();
