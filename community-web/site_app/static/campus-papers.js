(() => {
  // P42 covers use families of parametric curves in a common coordinate system.
  const {sin, cos, PI} = Math;
  function draw(canvas, index) {
    const ctx = canvas.getContext('2d');
    ctx.translate(360, 135);
    ctx.scale(2.3, 2.3);
    ctx.strokeStyle = getComputedStyle(canvas).color;
    ctx.lineWidth = .55;
    ctx.globalAlpha = .55;
    const mode = index % 6;
    for (let i = 0; i <= 36; i++) {
      const u = i / 36 - .5;
      ctx.beginPath();
      for (let j = 0; j <= 260; j++) {
        const t = 2 * PI * j / 260;
        let x, y;
        if (mode === 0 || mode === 5) {
          x = (105 + 22 * u) * cos(t) + 9 * sin(t * 2 + u);
          y = (41 + 13 * cos(t)) * sin(2 * t + u * 1.2) - 10 * cos(t + u);
        } else if (mode === 1) {
          x = (97 + 24 * u) * sin(2 * t + 1.1 * u);
          y = 60 * cos(3 * t - .25 * u);
        } else if (mode === 2) {
          x = (72 + 73 * u) * cos(t);
          y = (43 - 39 * u) * sin(t) + (44 + 50 * u) * cos(3 * t) * .64;
        } else if (mode === 3) {
          x = 290 * (t / (2 * PI) - .5);
          y = 144 * u + 13 * cos(2 * t + 3 * u) + 6 * sin(5 * t - 6 * u);
        } else {
          const r = 72 + 12 * sin(6 * t + 3 * u) + u * 28;
          x = r * cos(t) * 1.18;
          y = r * sin(t) * .65;
        }
        ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
  }
  document.querySelectorAll('.pp-art').forEach(draw);

  const copy = document.querySelector('[data-copy]');
  if (copy) {
    copy.hidden = false;
    copy.addEventListener('click', async () => {
      const citation = document.querySelector('.pp-citation');
      try {
        await navigator.clipboard.writeText(citation.querySelector('p').textContent);
        copy.textContent = '已复制';
      } catch {
        citation.open = true;
        citation.scrollIntoView({block: 'center'});
        const range = document.createRange();
        range.selectNodeContents(citation.querySelector('p'));
        getSelection().removeAllRanges();
        getSelection().addRange(range);
        copy.textContent = '请手动复制';
      }
    });
  }

  const local = document.querySelector('.pp-local');
  if (!local || !crypto.subtle) return;
  const input = local.querySelector('input');
  const status = local.querySelector('[role=status]');
  const controls = local.querySelector('.pp-controls');
  const panel = local.querySelector('.pp-document');
  const open = local.querySelector('[data-open]');
  const start = Number(local.dataset.start);
  const end = Number(local.dataset.end);
  let pdf;
  let page;
  let zoom;
  local.hidden = false;
  open.addEventListener('click', () => input.click());

  function busy(value) {
    open.disabled = value;
    for (const b of controls.querySelectorAll('button')) {
      const next = page + Number(b.dataset.step || 0);
      b.disabled = value || !pdf || next < 1 || next > pdf.numPages;
    }
  }
  async function displayPage() {
    busy(true);
    try {
      const sheet = await pdf.getPage(page);
      const width = panel.clientWidth * zoom;
      const scale = width / sheet.getViewport({scale: 1}).width;
      const viewport = sheet.getViewport({scale: scale * Math.min(devicePixelRatio, 2)});
      const canvas = document.createElement('canvas');
      canvas.width = Math.ceil(viewport.width);
      canvas.height = Math.ceil(viewport.height);
      canvas.style.width = Math.floor(width) + 'px';
      canvas.setAttribute('aria-label', 'PDF 第 ' + page + ' 页');
      await sheet.render({canvas, viewport}).promise;
      panel.replaceChildren(canvas);
      panel.scrollTo(0, 0);
      controls.querySelector('output').textContent = page + ' / ' + pdf.numPages;
      controls.querySelector('[data-size]').textContent = Math.round(zoom * 100) + '%';
      controls.hidden = false;
    } catch {
      controls.hidden = panel.hidden = true;
      status.textContent = '此页无法显示，请按标记在原文中核对。';
    } finally {
      busy(false);
    }
  }
  controls.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button || button.disabled) return;
    if (button.dataset.step) page += Number(button.dataset.step);
    else zoom = zoom === 2 ? 1 : zoom + .5;
    displayPage();
  });
  function displayTex(bytes) {
    const rows = new TextDecoder('utf-8', {fatal: true}).decode(bytes).split(/\r\n?|\n/);
    if (end > rows.length) throw Error();
    for (let n = Math.max(1, start - 5); n <= Math.min(rows.length, end + 5); n++) {
      const line = document.createElement('pre');
      line.textContent = n + '  ' + rows[n - 1];
      if (start <= n && n <= end) {
        const mark = document.createElement('mark');
        mark.append(line);
        panel.append(mark);
      } else panel.append(line);
    }
  }

  input.addEventListener('change', async () => {
    const file = input.files[0];
    if (!file) return;
    input.value = '';
    busy(true);
    panel.replaceChildren();
    panel.hidden = controls.hidden = true;
    status.textContent = '正在核对文件…';
    try {
      if (pdf) await pdf.destroy();
      pdf = null;
      if (file.size > 64 * 1024 * 1024) throw Error();
      const bytes = await file.arrayBuffer();
      const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
      if (Array.from(hash, x => x.toString(16).padStart(2, '0')).join('') !== local.dataset.digest) {
        status.textContent = '文件与归档版本不一致，请选择对应原文。';
        return;
      }
      panel.hidden = false;
      status.textContent = '文件与归档版本一致';
      if (local.dataset.kind === 'TeX') {
        displayTex(bytes);
      } else {
        const base = '/static/vendor/pdfjs/6.5.438/';
        const lib = await import(base + 'pdf.min.js');
        lib.GlobalWorkerOptions.workerSrc = base + 'pdf.worker.min.js';
        pdf = await lib.getDocument({
          data: new Uint8Array(bytes), cMapUrl: base + 'cmaps/', cMapPacked: true,
          standardFontDataUrl: base + 'standard_fonts/', wasmUrl: base + 'wasm/',
          isEvalSupported: false, canvasMaxAreaInBytes: 16000000
        }).promise;
        page = start;
        zoom = 1;
        await displayPage();
      }
    } catch {
      panel.hidden = controls.hidden = true;
      status.textContent = '暂时无法打开，请按定位说明查阅原文。';
    } finally {
      busy(false);
    }
  });
})();
