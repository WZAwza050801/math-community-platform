(() => {
  const {root, $, api, status, warn, save, base, page} = window.SpaceSession;
  const {render, fitLabel} = window.MathesisBoard;
  const path = '/board/history/state';
  const layer = $('[data-strokes]'), slider = $('[data-range]'), play = $('[data-play]');
  const pins = $('[data-pins]'), restore = $('[data-restore]'), earlier = $('[data-earlier]'), next = $('[data-next]');
  const controls = $('.rt-history');
  const steps = $('[data-steps]'), form = $('[data-snapshot]'), speed = $('[data-speed]');
  const other = page.querySelector('[data-other]');
  const kinds = {pen:'画笔', line:'直线', oval:'椭圆', math:'公式', text:'文字'};
  const kind = mark => mark.gone ? '移除笔迹' : kinds[mark.tool];
  let packet, index = -1, tick, busy = false;
  const selected = () => packet?.events[index]?.seq;
  function stop() {
    clearTimeout(tick);
    tick = null;
    play.textContent = '播放';
  }
  function apply(mark) {
    layer.querySelector('[data-mark="'+mark.id+'"]')?.remove();
    if (mark.gone) return;
    const group = render(mark);
    layer.append(group);
    fitLabel(group);
  }
  function records() {
    pins.replaceChildren(new Option('定位快照 · '+packet.pins.length,''));
    const names = new Map();
    for (const pin of packet.pins) {
      names.set(pin.seq,pin.name);
      pins.add(new Option(pin.name+' · 第 '+pin.seq+' 步',pin.seq));
    }
    pins.disabled = !names.size;
    if (!steps) return;
    steps.replaceChildren();
    packet.events.forEach((event, at) => {
      const row = document.createElement('button');
      row.type = 'button';
      row.dataset.seq = event.seq;
      const number = document.createElement('span');
      number.textContent = '第 '+event.seq+' 步';
      number.style.setProperty('--dot',window.MathesisBoard.colors[event.mark.color] || 'var(--muted)');
      const label = document.createElement('strong');
      label.textContent = names.get(event.seq) || kind(event.mark);
      const time = document.createElement('small');
      time.textContent = (names.has(event.seq) ? '快照 · ' : '')+event.when;
      row.append(number,label,time);
      row.onclick = () => {
        stop();
        show(at);
        if (matchMedia('(max-width: 1080px)').matches) $('.rt-stage').scrollIntoView({block:'nearest'});
      };
      steps.prepend(row);
    });
    steps.scrollTop = 0;
  }
  function show(at) {
    if (at < index) {
      layer.replaceChildren();
      packet.base.forEach(apply);
      index = -1;
    }
    while (index < at) apply(packet.events[++index].mark);
    slider.value = Math.max(0,at);
    const event = packet.events[index];
    const position = event ? '第 '+event.seq+' 步 / '+packet.head : '暂无记录';
    $('[data-position]').textContent = position;
    slider.setAttribute('aria-valuetext', position);
    $('[data-kind]').textContent = event ? kind(event.mark) : '组内可见';
    $('[data-time]').textContent = event?.when || '';
    $('[data-empty]').hidden = !!event;
    const pin = packet.pins.find(p=>p.seq === selected());
    pins.value = pin ? String(pin.seq) : '';
    other.href = other.dataset.other+(event ? '?at='+event.seq : '');
    if (steps) {
      steps.querySelector('[aria-current]')?.removeAttribute('aria-current');
      const active = steps.querySelector('[data-seq="'+selected()+'"]');
      if (active) {
        active.setAttribute('aria-current','step');
        const box = steps.getBoundingClientRect(), row = active.getBoundingClientRect();
        if (row.top < box.top) steps.scrollTop += row.top-box.top;
        else if (row.bottom > box.bottom) steps.scrollTop += row.bottom-box.bottom;
      }
    }
    if (restore) restore.disabled = !event || packet.head === event.seq;
    if (form) {
      if (form.dataset.seq !== String(selected())) $('[data-name]').value = '';
      form.dataset.seq = selected();
      form.hidden = !event || !!pin;
    }
    $('[data-title]').textContent = pin ? pin.name : (form ? '版本快照' : '导出画布');
    $('[data-back]').disabled = !event || (!index && !packet.older);
    $('[data-forward]').disabled = !event || event.seq === packet.head;
    $('[data-attach]').disabled = !event;
    root.querySelectorAll('[data-export]').forEach(b => b.disabled = !event);
    if (!event || event.seq === packet.head) stop();
  }
  function lock(value) {
    busy = value;
    controls.inert = value;
    if (value) { stop(); warn(''); }
  }
  async function load(query='', first=false) {
    if (busy) return false;
    lock(true);
    try {
      const data = await api(path+query);
      if (page.hidden) return false;
      packet = data;
      index = -1;
      layer.replaceChildren();
      packet.base.forEach(apply);
      const events = packet.events;
      slider.max = Math.max(0,events.length-1);
      slider.disabled = events.length < 2;
      play.disabled = !events.length || (events.length === 1 && !packet.older && events[0].seq === packet.head);
      earlier.hidden = !packet.older;
      next.hidden = !events.length || events.at(-1).seq === packet.head;
      $('[data-step-range]').textContent = events.length ? '第 '+events[0].seq+'–'+events.at(-1).seq+' 步' : '';
      records();
      show(first && events.length ? 0 : events.length-1);
      status('已载入 · 仅组内可见');
      return true;
    } catch (e) { warn(e.message); status('加载失败，请重试'); return false; }
    finally { lock(false); }
  }
  function move(direction) {
    const at = index+direction;
    if (at < 0) return load('?at='+packet.older);
    if (at >= packet.events.length) return load('?after='+selected(),true);
    show(at);
    return true;
  }
  function schedule() {
    clearTimeout(tick);
    if (selected() === packet.head || document.hidden || page.hidden) return stop();
    play.textContent = '暂停';
    tick = setTimeout(async () => {
      if (await move(1)) schedule();
    },420 / Number(speed.value));
  }
  play.onclick = async () => {
    if (tick) return stop();
    if (selected() === packet.head) {
      if (packet.older) {
        if (!await load('?after=0',true)) return;
      } else show(0);
    }
    schedule();
  };
  speed.onchange = () => { if (tick) schedule(); };
  document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
  slider.oninput = () => { stop(); show(Number(slider.value)); };
  $('[data-back]').onclick = () => { stop(); move(-1); };
  $('[data-forward]').onclick = () => { stop(); move(1); };
  pins.onchange = () => { if (pins.value) load('?at='+pins.value); };
  earlier.onclick = () => load('?at='+packet.older);
  next.onclick = () => load('?after='+packet.events.at(-1).seq,true);
  $('[data-newest]').onclick = () => load();
  const paper = $('.wk-paper');
  let scale = 100;
  function resize(value) {
    const x = (paper.scrollLeft+paper.clientWidth/2)/paper.scrollWidth;
    const y = (paper.scrollTop+paper.clientHeight/2)/paper.scrollHeight;
    scale = value;
    paper.querySelector('svg').style.width = scale+'%';
    paper.scrollLeft = x*paper.scrollWidth-paper.clientWidth/2;
    paper.scrollTop = y*paper.scrollHeight-paper.clientHeight/2;
    $('[data-scale]').textContent = scale+'%';
    $('[data-minus]').disabled = scale === 100;
    $('[data-plus]').disabled = scale === 300;
  }
  $('[data-minus]').onclick = () => resize(scale-25);
  $('[data-plus]').onclick = () => resize(scale+25);
  $('[data-fit]').onclick = () => resize(100);
  resize(100);
  async function change(data) {
    if (busy || !selected()) return;
    lock(true);
    try {
      const result = await api(path,{...data,seq:selected(),head:packet.head});
      lock(false);
      if (await load('?at='+result.seq)) {
        status(data.action === 'pin' ? '快照已保存' : '已恢复，原画布保留在快照中');
      }
    } catch (e) { warn(e.message); }
    finally { lock(false); }
  }
  if (form) {
    $('[data-name]').onfocus = stop;
    form.onsubmit = e => {
      e.preventDefault();
      change({action:'pin', name:$('[data-name]').value.trim()});
    };
    $('[data-pin]').disabled = false;
  }
  if (restore) restore.onclick = () => {
    stop();
    if (confirm('将全组白板恢复到第 '+selected()+' 步？当前画布会自动保留为快照。')) change({action:'restore'});
  };
  $('[data-attach]').onclick = () => {
    if (selected()) location.assign(base+'/document?board='+selected());
  };

  // Browser SVG serialization drops foreignObject math in some engines. Paint paths
  // at 2x resolution and rasterize the same KaTeX label nodes on a local surface.
  async function raster() {
    const output = document.createElement('canvas');
    output.width = 2400;
    output.height = 1500;
    const ctx = output.getContext('2d');
    ctx.scale(2,2);
    ctx.fillStyle = 'white';
    ctx.fillRect(0,0,1200,750);
    const labels = document.createElement('div');
    labels.style.cssText = 'position:fixed;left:-1600px;top:0;width:1200px;height:750px;overflow:hidden;pointer-events:none';
    for (const group of layer.children) {
      const shape = group.lastElementChild;
      const attr = name => Number(shape.getAttribute(name));
      if (shape.localName === 'foreignObject') {
        const label = shape.firstElementChild.cloneNode(true);
        Object.assign(label.style,{position:'absolute',left:attr('x')+'px',top:attr('y')+'px',maxWidth:attr('width')+'px'});
        labels.append(label);
      } else {
        ctx.strokeStyle = shape.getAttribute('stroke');
        ctx.lineWidth = attr('stroke-width');
        ctx.lineJoin = ctx.lineCap = 'round';
        if (shape.localName === 'ellipse') {
          ctx.beginPath();
          ctx.ellipse(attr('cx'),attr('cy'),attr('rx'),attr('ry'),0,0,Math.PI*2);
          ctx.stroke();
        } else ctx.stroke(new Path2D(shape.getAttribute('d')));
      }
    }
    if (labels.childElementCount) {
      document.body.append(labels);
      try {
        await document.fonts.ready;
        const canvas = await window.html2canvas(labels,{scale:2,backgroundColor:null,logging:false});
        ctx.drawImage(canvas,0,0,1200,750);
      } finally { labels.remove(); }
    }
    return output;
  }
  // Single-page PDF with the high-resolution JPEG as its only image resource.
  function pdf(canvas) {
    const bytes = Uint8Array.from(atob(canvas.toDataURL('image/jpeg',.96).split(',')[1]),c=>c.charCodeAt(0));
    const parts = [], offsets = [0];
    let length = 0;
    function append(part) { parts.push(part); length += part.length; }
    function object(value) {
      offsets.push(length);
      append((offsets.length-1)+' 0 obj\n'+value+'\nendobj\n');
    }
    append('%PDF-1.4\n');
    object('<< /Type /Catalog /Pages 2 0 R >>');
    object('<< /Type /Pages /Kids [3 0 R] /Count 1 >>');
    object('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 960 600] /Resources << /XObject << /Board 5 0 R >> >> /Contents 4 0 R >>');
    const commands = 'q 960 0 0 600 0 0 cm /Board Do Q\n';
    object('<< /Length '+commands.length+' >>\nstream\n'+commands+'endstream');
    offsets.push(length);
    append('5 0 obj\n<< /Type /XObject /Subtype /Image /Width '+canvas.width+' /Height '+canvas.height+
      ' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length '+bytes.length+' >>\nstream\n');
    append(bytes);
    append('\nendstream\nendobj\n');
    const xref = length;
    append('xref\n0 6\n0000000000 65535 f \n');
    for (const offset of offsets.slice(1)) append(String(offset).padStart(10,'0')+' 00000 n \n');
    append('trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n'+xref+'\n%%EOF\n');
    return new Blob(parts,{type:'application/pdf'});
  }
  root.querySelectorAll('[data-export]').forEach(button => button.onclick = async () => {
    if (busy || !selected()) return;
    lock(true);
    try {
      await api('/check');
      const type = button.dataset.export;
      const canvas = await raster();
      const blob = type === 'pdf' ? pdf(canvas) : await new Promise(resolve => canvas.toBlob(resolve));
      if (!blob) throw new Error('未能生成文件。');
      await api('/check');
      save(blob,'Mathesis-board-'+selected()+'.'+type);
      status('已生成 '+type.toUpperCase());
    } catch (e) { warn(e.message); }
    finally { lock(false); }
  });
  load(root.dataset.at === '0' ? '' : '?at='+root.dataset.at);
  setInterval(async () => {
    if (busy || page.hidden || document.hidden) return;
    try { await api('/check'); } catch { status('等待重新连接'); }
  },4000);
})();
