(() => {
  const status = document.querySelector('[data-share-status]');
  let timer;
  function feedback(message) {
    clearTimeout(timer);
    status.textContent = message;
    status.hidden = false;
    timer = setTimeout(() => { status.hidden = true; }, 3500);
  }

  for (const button of document.querySelectorAll('[data-copy-link]')) {
    button.addEventListener('click', async () => {
      const input = button.previousElementSibling;
      try {
        await navigator.clipboard.writeText(input.value);
        feedback('已复制链接');
      } catch {
        input.focus();
        input.select();
        input.setSelectionRange(0, input.value.length);
        feedback('链接已选中，请长按或按 Ctrl+C 复制');
      }
    });
  }

  function codeImage(url) {
    const code = window.qrcode(0, 'Q');
    code.addData(url);
    code.make();
    const count = code.getModuleCount();
    const unit = 12;
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = (count + 8) * unit;
    const pen = canvas.getContext('2d');
    pen.fillStyle = 'white';
    pen.fillRect(0, 0, canvas.width, canvas.height);
    pen.fillStyle = '#112928';
    for (let row = 0; row < count; row++) {
      for (let col = 0; col < count; col++) {
        if (code.isDark(row, col)) pen.fillRect((col + 4) * unit, (row + 4) * unit, unit, unit);
      }
    }
    return canvas.toDataURL('image/png');
  }

  for (const image of document.querySelectorAll('[data-qr]')) {
    try {
      image.src = codeImage(image.dataset.qr);
      const save = image.parentElement.querySelector('[data-qr-save]');
      if (save) {
        save.href = image.src;
        save.hidden = false;
      }
    } catch {
      image.hidden = true;
      feedback('二维码生成失败，请直接复制链接');
    }
  }

  const download = document.querySelector('[data-card-download]');
  if (!download) return;
  const card = document.querySelector('[data-card]');
  const result = document.querySelector('.sh-result');
  const save = result.querySelector('[data-save]');
  download.disabled = false;
  download.addEventListener('click', async () => {
    download.disabled = true;
    try {
      await card.querySelector('img').decode();
      await document.fonts.ready;
      const canvas = await window.html2canvas(card, {
        scale: 2, logging: false, backgroundColor: '#faf9f3',
        onclone(doc, copy) {
          // A fixed print width keeps short lines and the QR readable on small phones.
          copy.style.width = '540px';
          copy.style.padding = '32px';
          copy.querySelector('.sh-title').style.fontSize = '26px';
          for (const math of copy.querySelectorAll('.katex-display, .is-wide')) {
            if (math.scrollWidth > math.clientWidth && math.clientWidth) {
              math.style.fontSize = (math.clientWidth / math.scrollWidth * 0.97) + 'em';
            }
          }
        },
      });
      const data = canvas.toDataURL('image/png');
      result.querySelector('img').src = data;
      save.download = 'Mathesis-' + download.dataset.cardDownload + '.png';
      save.href = data;
      result.showModal();
      save.click();
    } catch {
      feedback('题卡生成失败，请刷新重试或复制链接');
    } finally {
      download.disabled = false;
    }
  });
})();
