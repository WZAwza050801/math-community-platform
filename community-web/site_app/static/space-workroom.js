(() => {
  const root = document.querySelector('[data-work]');
  if (!root) return;
  const page = root.closest('[data-private-owner]');
  const status = root.querySelector('[data-status]');
  const error = root.querySelector('[data-work-error]');
  const url = root.dataset.work === 'board' ? root.dataset.url + '/board' : location.pathname + location.search;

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

  let writing = false, polling = false;
  const dirty = form => [...form.elements].some(field =>
    field.matches('textarea') ? field.value !== field.defaultValue :
    field.matches('select') && field.selectedIndex !== (field.querySelector('[selected]')?.index ?? 0));
  const busy = () => root.querySelector('[data-items] details[open], [data-items] form :focus, .wk-item :focus') ||
    [...root.querySelectorAll('form')].some(dirty);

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
      status.textContent = '有新进展，完成编辑后同步';
      if (busy() || writing) return;
      const doc = new DOMParser().parseFromString(await (await request(url)).text(), 'text/html');
      const fresh = doc.querySelector('[data-work]');
      if (!fresh || busy() || writing || page.hidden) return;
      verify(fresh.closest('[data-private-owner]').dataset.privateOwner);
      const items = fresh.querySelector('[data-items]');
      root.querySelector('[data-items]').replaceWith(items);
      items.querySelectorAll('[data-problem-math]').forEach(el => window.renderArchiveProblemMath?.(el));
      root.dataset.stamp = fresh.dataset.stamp;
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
    if ([...root.querySelectorAll('form')].some(other => other !== form && dirty(other)) &&
        !confirm('另一个表单中有未提交的修改。继续操作会丢失这些修改，仍要继续吗？')) return;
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
    const svg = board.querySelector('.wk-paper > svg');
    const layer = svg.querySelector('[data-layer]');
    const preview = svg.querySelector('[data-preview]');
    const field = board.querySelector('.wk-label input');
    const guide = board.querySelector('[data-guide]');
    const undo = board.querySelector('[data-undo]');
    const retry = board.querySelector('[data-retry]');
    const colors = {ink:'#1f2940', blue:'#255ac4', green:'#087a63', red:'#c24035'};
    const tips = {
      pen:'单指书写，双指缩放或移动。', line:'从起点拖到终点。', oval:'沿外接矩形的对角线拖动。',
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
    const symbols = board.querySelector('[data-symbols]');
    symbols.addEventListener('click', e => {
      const code = e.target.dataset.insert;
      if (!code) return;
      if (field.value.length + code.length > field.maxLength) {
        warn('标注最多 300 个字符。');
        return;
      }
      const start = field.selectionStart, end = field.selectionEnd;
      const cursor = start + code.indexOf('{') + 1;
      field.setRangeText(code.replace('{}', () => '{' + field.value.slice(start,end) + '}'), start, end);
      field.focus();
      field.setSelectionRange(cursor, cursor + end - start);
      field.dispatchEvent(new Event('input', {bubbles:true}));
    });

    function element(tag, attrs) {
      const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
      Object.entries(attrs).forEach(([name,value]) => el.setAttribute(name, String(value)));
      return el;
    }
    function strokePath(points) {
      const [x, y] = points[0];
      let path = 'M' + x + ' ' + y;
      for (let i = 1; i < points.length - 1; i++) {
        const [u,v] = points[i], [a,b] = points[i+1];
        path += ' Q' + u + ' ' + v + ' ' + (u+a)/2 + ' ' + (v+b)/2;
      }
      return path + ' L' + points[points.length-1].join(' ');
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
        const common = {stroke:ink, fill:'none', 'stroke-width':mark.width || 4, 'stroke-linecap':'round','stroke-linejoin':'round'};
        const shape = mark.tool === 'oval' ?
          element('ellipse', {...common,cx:(x+endX)/2,cy:(y+endY)/2,rx:Math.abs(x-endX)/2,ry:Math.abs(y-endY)/2}) :
          element('path', {...common, d:strokePath(mark.points)});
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
    const labels = root.querySelector('[data-labels]');
    let listed = '';
    function updateLabels() {
      if (!labels) return;
      const latest = [...layer.querySelectorAll('foreignObject')].slice(-5).reverse();
      const ids = latest.map(box => box.parentNode.dataset.mark).join(',');
      if (ids === listed) return;
      listed = ids;
      root.querySelector('[data-no-labels]').hidden = !!latest.length;
      root.querySelector('[data-locate-tip]').hidden = !latest.length;
      labels.replaceChildren(...latest.map(box => {
        const item = document.createElement('li');
        const button = document.createElement('button');
        const content = box.firstElementChild.cloneNode(true);
        content.removeAttribute('style');
        content.className = 'wb-excerpt';
        button.type = 'button';
        button.append(content);
        button.addEventListener('click', () => {
          const {x,y,width,height} = box.getBBox();
          const value = Math.min(2.5, 1100 / width);
          zoom(value, null, null, (x+width/2)/1200, (y+height/2)/750);
          box.classList.add('wb-selected');
          setTimeout(() => box.classList.remove('wb-selected'), 2200);
          svg.focus({preventScroll:true});
          paper.scrollIntoView({block:'center'});
        });
        item.append(button);
        return item;
      }));
    }
    let refreshAgain = false;
    async function pull() {
      if (page.hidden || document.hidden) return;
      if (syncing) {
        refreshAgain = true;
        return;
      }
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
        updateLabels();
        if (!queue.length) status.textContent = '已同步';
      } catch {
        status.textContent = '连接中断，正在重试';
      } finally {
        syncing = false;
        if (refreshAgain) {
          refreshAgain = false;
          pull();
        }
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
          if (!exc.status || exc.status === 429 || exc.status >= 500) {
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
    // A preview is transient. Only send() above can commit a finished mark.
    const liveLayer = svg.querySelector('[data-live-strokes]');
    const writers = board.querySelector('[data-writers]');
    const indicator = board.querySelector('[data-live-status]');
    let stream, lastPacket = 0, lastPush = 0, fallback = false;
    let retryOnConnect = false;
    const roster = root.querySelector('[data-viewers]');
    const present = board.querySelector('[data-present]');
    let rosterKey = '';
    function showViewers(viewers, strokes) {
      const count = viewers.length ? viewers.length + ' 人同屏' : '等待同步';
      if (present.textContent !== count) present.textContent = count;
      if (!roster) return;
      const writing = new Set(strokes.map(mark => mark.handle));
      const key = JSON.stringify([viewers, [...writing]]);
      if (rosterKey === key) return;
      rosterKey = key;
      root.querySelector('[data-total]').textContent = viewers.length ? viewers.length + ' 人' : '等待同步';
      roster.replaceChildren(...viewers.map(({handle,nickname}) => {
        const item = document.createElement('li');
        const avatar = document.createElement('span');
        const name = document.createElement('strong');
        const account = document.createElement('small');
        const tag = document.createElement('span');
        avatar.textContent = Array.from(nickname || handle)[0];
        avatar.setAttribute('aria-hidden','true');
        name.textContent = nickname || handle;
        account.textContent = '@' + handle;
        tag.className = 'rs-tag';
        tag.textContent = handle === page.dataset.privateOwner ? '我' : writing.has(handle) ? '书写中' : '在线';
        item.classList.toggle('wb-writing', writing.has(handle));
        item.append(avatar, name, account, tag);
        return item;
      }));
    }
    function applyLive(data) {
      verify(data.handle);
      if (document.hidden || page.hidden) return;
      lastPacket = Date.now();
      showViewers(data.viewers || [], data.strokes);
      // The browser's online event can precede a working route to campus.
      if (retryOnConnect && !writing) {
        retryOnConnect = false;
        if (!retry.hidden) send();
      }
      const nodes = data.strokes.map(mark => {
        const g = render(mark);
        const [x,y] = mark.points[mark.points.length - 1];
        g.dataset.writer = mark.handle;
        g.append(element('circle', {cx:x, cy:y, r:8, fill:colors[mark.color], stroke:'white', 'stroke-width':2}));
        return g;
      });
      liveLayer.replaceChildren(...nodes);
      writers.textContent = data.strokes.length ?
        data.strokes.map(a => '@' + a.handle).join('、') + ' 正在书写' : '';
      if (data.seq !== seq) pull();
    }
    function clearLive() {
      showViewers([], []);
      liveLayer.replaceChildren();
      writers.textContent = '';
    }
    function connect() {
      if (document.hidden || stream || !window.EventSource) return;
      stream = new EventSource(url+'/live');
      stream.onmessage = event => {
        lastPush = Date.now();
        indicator.textContent = '实时同步';
        indicator.dataset.ready = 'true';
        applyLive(JSON.parse(event.data));
      };
      stream.addEventListener('revoked', () => {
        stream.close();
        clearLive();
        revoke();
      });
      stream.onerror = () => {
        indicator.textContent = '重连中';
        indicator.dataset.ready = 'false';
      };
    }
    async function recover() {
      if (page.hidden || document.hidden || fallback) return;
      const age = Date.now() - lastPacket;
      if (age > 3800) clearLive();
      if (Date.now() - lastPush < 2400) return;
      if (stream && stream.readyState === EventSource.CLOSED) {
        stream.close();
        stream = null;
        connect();
      }
      const previous = lastPacket;
      fallback = true;
      try {
        const data = await (await request(url + '/live?once=1')).json();
        if (previous === lastPacket) {
          applyLive(data);
          indicator.dataset.ready = 'false';
          indicator.textContent = '备用同步';
        }
      } catch {
        indicator.dataset.ready = 'false';
        indicator.textContent = '等待网络';
      } finally {
        fallback = false;
      }
    }

    let nextInk = 0, inFlight = false, inkTimer = 0;
    async function broadcast() {
      clearTimeout(inkTimer);
      if (!active || active.tap || inFlight || document.hidden || page.hidden) return;
      const wait = nextInk - performance.now();
      if (wait > 0) {
        inkTimer = setTimeout(broadcast, wait + 1);
        return;
      }
      const stroke = active;
      if (stroke.data.tool !== 'pen' && stroke.data.points.length < 2) return;
      inFlight = true;
      stroke.sent = true;
      stroke.dirty = false;
      nextInk = performance.now() + 100;
      try {
        await request(url+'/live', {method:'POST', headers:{'Content-Type':'application/json'},
          body: JSON.stringify({...stroke.data, csrf, action:'preview'}), signal: AbortSignal.timeout(2300)});
      } catch {
        indicator.textContent = '预览暂停';
        indicator.dataset.ready = 'false';
      } finally {
        inFlight = false;
        if (stroke.cancelled) cancelInk(stroke);
        if (active && !active.tap) inkTimer = setTimeout(broadcast, active.dirty ? 0 : 1100);
      }
    }
    function cancelInk(stroke) {
      if (!stroke.sent) return;
      request(url+'/live', {method:'POST', keepalive:true, headers:{'Content-Type':'application/json'},
        body: JSON.stringify({csrf, action:'cancel', key:stroke.data.key})}).catch(() => {});
    }

    const paper = svg.parentElement;
    const zoomButton = board.querySelector('[data-zoom]');
    const focusButton = board.querySelector('[data-focus]');
    const onlyPen = board.querySelector('[data-only-pen]');
    const thickness = board.querySelector('[data-thickness]');
    let scale = 1;
    function zoom(value, x, y, originX, originY) {
      scale = Math.max(1, Math.min(6, value));
      paper.classList.toggle('wk-wide', scale > 1);
      svg.style.setProperty('--wb-zoom', scale);
      paper.scrollLeft = originX * svg.clientWidth - (x ?? paper.clientWidth/2);
      paper.scrollTop = originY * svg.clientHeight - (y ?? paper.clientHeight/2);
      board.querySelector('[data-percent]').textContent = Math.round(scale * 100) + '%';
      board.querySelector('[data-scale=out]').disabled = scale <= 1;
      board.querySelector('[data-scale=in]').disabled = scale >= 6;
      zoomButton.textContent = scale > 1 ? '适应屏幕' : '放大';
      zoomButton.setAttribute('aria-pressed', String(scale > 1));
    }
    function centeredZoom(value) {
      zoom(value, null, null, .5, .5);
    }
    zoomButton.addEventListener('click', () => centeredZoom(scale > 1 ? 1 : 2.5));
    for (const button of board.querySelectorAll('[data-scale]')) {
      button.addEventListener('click', () => {
        const x = paper.clientWidth/2, y = paper.clientHeight/2;
        const anchor = paperPoint(x, y);
        zoom(scale + (button.dataset.scale === 'in' ? .5 : -.5), x, y, anchor.x, anchor.y);
      });
    }
    function toggleFocus() {
      const on = board.classList.toggle('wk-focused');
      focusButton.textContent = on ? '退出专注' : '专注书写';
      focusButton.setAttribute('aria-pressed', String(on));
      requestAnimationFrame(() => centeredZoom(on ? Math.max(1, paper.clientHeight * 1.6 / paper.clientWidth) : 1));
    }
    focusButton.addEventListener('click', toggleFocus);
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && board.classList.contains('wk-focused')) toggleFocus();
    });
    onlyPen.addEventListener('click', () => {
      const enabled = onlyPen.getAttribute('aria-pressed') !== 'true';
      onlyPen.setAttribute('aria-pressed', String(enabled));
      guide.textContent = enabled ? '仅触控笔落墨，手指可移动和缩放。' : tips[tool];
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
        symbols.hidden = tool !== 'math';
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
    const touches = new Map();
    let gesture = null, frame = 0;
    function cancelActive() {
      if (!active) return;
      const stroke = active;
      active = null;
      stroke.cancelled = true;
      stroke.node.remove();
      cancelAnimationFrame(frame);
      frame = 0;
      clearTimeout(inkTimer);
      if (!inFlight) cancelInk(stroke);
    }
    function fingers() {
      const [a, b=a] = touches.values();
      const rect = paper.getBoundingClientRect();
      return {x:(a.x+b.x)/2-rect.left, y:(a.y+b.y)/2-rect.top,
              distance:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y))};
    }
    function paperPoint(x, y) {
      const outer = paper.getBoundingClientRect(), inner = svg.getBoundingClientRect();
      return {x:(x+outer.left-inner.left)/inner.width, y:(y+outer.top-inner.top)/inner.height};
    }
    function beginPan() {
      const p = fingers();
      gesture = {scale, distance:p.distance, ...paperPoint(p.x, p.y)};
    }
    function samplePoint(e) {
      const p = coordinates(e);
      const {tool,points} = active.data;
      if (tool === 'pen') {
        const last = points[points.length-1];
        if (last[0] === p[0] && last[1] === p[1]) return;
        if (points.length >= 512) active.data.points = points.filter((_,i) => i%2 === 0);
        active.data.points.push(p);
      } else {
        points[1] = p;
      }
      active.dirty = true;
    }
    function paint() {
      frame = 0;
      if (!active) return;
      const fresh = render(active.data);
      active.node.replaceWith(fresh);
      active.node = fresh;
      broadcast();
    }
    svg.addEventListener('pointerdown', e => {
      if (e.button !== 0 || page.hidden || active?.type === 'pen') return;
      const finger = e.pointerType === 'touch';
      if (finger || tool === 'pan') {
        svg.setPointerCapture(e.pointerId);
        touches.set(e.pointerId, {x:e.clientX, y:e.clientY});
        if (tool === 'pan' || touches.size > 1 || gesture ||
            (finger && onlyPen.getAttribute('aria-pressed') === 'true')) {
          cancelActive();
          beginPan();
          return;
        }
      }
      if (e.pointerType === 'pen') {
        // A palm may already be resting on the screen as the stylus lands.
        if (active?.type === 'touch') cancelActive();
        touches.clear();
        gesture = null;
      }
      if (active || gesture || !e.isPrimary) return;
      warn('');
      svg.setPointerCapture(e.pointerId);
      const key = Array.from(crypto.getRandomValues(new Uint8Array(16)), v => v.toString(16).padStart(2,'0')).join('');
      const data = {action:'add', key, tool, color, points:[coordinates(e)], width:Number(thickness.value)};
      const label = tool === 'math' || tool === 'text';
      if (label && (!field.value.trim() || !sample())) {
        warn('先填写有效的标注，再轻点白板。');
        field.focus();
        return;
      }
      if (label) data.text = field.value.trim();
      const tap = label || tool === 'erase';
      const node = tap ? element('g', {}) : render(data);
      preview.append(node);
      active = {pointer:e.pointerId,type:e.pointerType,data,node,dirty:true,tap,
                target:e.target.closest('[data-mark]')};
      if (!tap) broadcast();
    });
    svg.addEventListener('pointermove', e => {
      if (touches.has(e.pointerId)) {
        touches.set(e.pointerId, {x:e.clientX, y:e.clientY});
        if (gesture) {
          const p = fingers();
          zoom(gesture.scale*p.distance/gesture.distance,p.x,p.y,gesture.x,gesture.y);
          return;
        }
      }
      if (active?.pointer !== e.pointerId || active.tap) return;
      for (const point of e.getCoalescedEvents?.() || []) samplePoint(point);
      samplePoint(e);
      if (!frame) frame = requestAnimationFrame(paint);
    });
    function finish(e) {
      if (touches.delete(e.pointerId) && gesture) {
        if (touches.size) beginPan();
        else gesture = null;
      }
      if (active?.pointer !== e.pointerId) return;
      if (e.type !== 'pointerup') {
        cancelActive();
        return;
      }
      const stroke = active;
      cancelAnimationFrame(frame);
      frame = 0;
      clearTimeout(inkTimer);
      if (!stroke.tap) samplePoint(e);
      active = null;
      if (stroke.data.tool === 'erase') {
        stroke.node.remove();
        erase(stroke.target);
        return;
      }
      const final = render(stroke.data);
      stroke.node.replaceWith(final);
      fitLabel(final);
      push(stroke.data,final);
    }
    for (const name of ['pointerup','pointercancel','lostpointercapture']) svg.addEventListener(name, finish);
    svg.addEventListener('contextmenu', e => e.preventDefault());
    function pause() {
      cancelActive();
      touches.clear();
      gesture = null;
      stream?.close();
      stream = null;
      lastPush = 0;
      clearLive();
    }
    function resume() {
      connect();
      pull();
    }
    document.addEventListener('visibilitychange', () => document.hidden ? pause() : resume());
    window.addEventListener('online', () => {
      retryOnConnect = !!queue.length;
      if (!page.hidden && !document.hidden) resume();
    });
    window.addEventListener('pagehide', pause);
    window.addEventListener('pageshow', resume);
    window.addEventListener('beforeunload', e => {
      if (queue.length && !page.hidden) { e.preventDefault(); e.returnValue = true; }
    });
    setInterval(recover, 700);
    resume();
  }
})();
