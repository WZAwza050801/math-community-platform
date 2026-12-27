(() => {
  const {root, $, api, status, warn, save, base, page} = window.SpaceSession;
  const {render, fitLabel} = window.MathesisBoard;
  const path = '/board/history/state';
  const layer = $('[data-strokes]'), slider = $('[data-range]'), play = $('[data-play]');
  const pins = $('[data-pins]'), restore = $('[data-restore]'), earlier = $('[data-earlier]'), next = $('[data-next]');
  const controls = $('.rt-history');
  let packet, index = -1, tick, busy = false;
  const selected = () => packet?.events[index]?.seq;
  function stop() {
    clearInterval(tick);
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
  function show(at) {
    if (at < index) {
      layer.replaceChildren();
      packet.base.forEach(apply);
      index = -1;
    }
    while (index < at) apply(packet.events[++index].mark);
    slider.value = Math.max(0,at);
    const event = packet.events[index];
    $('[data-position]').textContent = event ? '第 '+event.seq+' 步 / '+packet.head : '还没有已保存的笔迹';
    $('[data-time]').textContent = event?.when || '';
    pins.value = packet.pins.some(p=>p.seq === selected()) ? String(selected()) : '';
    if (restore) restore.disabled = !event || packet.head === event.seq;
    $('[data-pin]').disabled = !event || !!pins.value;
    $('[data-attach]').disabled = !event;
    root.querySelectorAll('[data-export]').forEach(b => b.disabled = !event);
    if (index === packet.events.length-1) stop();
  }
  function lock(value) {
    busy = value;
    controls.inert = value;
    if (value) { stop(); warn(''); }
  }
  async function load(at=0, start=false) {
    if (busy) return;
    lock(true);
    try {
      packet = await api(path+(at ? '?at='+at : ''));
      status('已获取最新记录');
      index = -1;
      layer.replaceChildren();
      packet.base.forEach(apply);
      slider.max = Math.max(0,packet.events.length-1);
      play.disabled = slider.disabled = packet.events.length < 2;
      earlier.hidden = !packet.older;
      next.hidden = !at || at >= packet.head;
      pins.replaceChildren(new Option('定位快照 · '+packet.pins.length,''));
      for (const pin of packet.pins) pins.add(new Option(pin.name+' · 第 '+pin.seq+' 步',pin.seq));
      show(start ? 0 : packet.events.length-1);
    } catch (e) { warn(e.message); status('加载失败，请重试'); }
    finally { lock(false); }
  }
  slider.oninput = () => { stop(); show(Number(slider.value)); };
  play.onclick = () => {
    if (tick) return stop();
    if (index === packet.events.length-1) show(0);
    play.textContent = '暂停';
    tick = setInterval(() => show(index+1),420);
  };
  pins.onchange = () => { if (pins.value) load(Number(pins.value)); };
  earlier.onclick = () => load(packet.older);
  next.onclick = () => load(Math.min(packet.events.at(-1).seq+80,packet.head),true);
  $('[data-newest]').onclick = () => load();
  async function change(data) {
    if (busy || !selected()) return;
    lock(true);
    try {
      const result = await api(path,{...data,seq:selected(),head:packet.head});
      $('[data-name]').value = '';
      lock(false);
      await load(result.seq);
      status(data.action === 'pin' ? '快照已保存' : '已恢复，原画布保留在快照中');
    } catch (e) { warn(e.message); }
    finally { lock(false); }
  }
  $('[data-pin]').onclick = () => change({action:'pin', name:$('[data-name]').value.trim()});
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
      save(blob,'Mathesis-board-'+selected()+'.'+type);
      status('已生成 '+type.toUpperCase());
    } catch (e) { warn(e.message); }
    finally { lock(false); }
  });
  const at = new URLSearchParams(location.search).get('at');
  load(/^[1-9][0-9]{0,17}$/.test(at) ? Number(at) : 0);
  setInterval(async () => {
    if (busy || page.hidden || document.hidden) return;
    try { await api('/check'); } catch { status('等待重新连接'); }
  },4000);
})();
