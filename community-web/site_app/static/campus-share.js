(() => {
  const status = document.querySelector('[data-share-status]');
  let timer;
  function feedback(message) {
    clearTimeout(timer);
    status.textContent = message;
    status.hidden = false;
    timer = setTimeout(() => { status.hidden = true; }, 3500);
  }

  const page = document.querySelector('[data-share-page]');
  function record(channel) {
    if (!page || page.dataset.direct !== '1') return;
    const body = new URLSearchParams({csrf: page.dataset.token, action: 'record', channel});
    fetch(page.dataset.endpoint, {method: 'POST', credentials: 'same-origin', body, keepalive: true})
      .then(response => { if (!response.ok) feedback('操作成功，分享记录未保存'); })
      .catch(() => feedback('操作成功，分享记录未保存'));
  }
  const form = document.querySelector('[data-scope-form]');
  if (form) {
    function updateScope() {
      for (const label of form.querySelectorAll('[data-choice]')) {
        const active = form.elements.scope.value === label.dataset.choice;
        label.hidden = !active;
        label.querySelector('select').disabled = !active;
        label.querySelector('select').required = active;
      }
    }
    form.elements.scope.addEventListener('change', updateScope);
    updateScope();
  }
  for (const button of document.querySelectorAll('[data-native]')) {
    button.addEventListener('click', async () => {
      const payload = {url: button.dataset.url, title: button.dataset.title,
                       text: 'Mathesis · ' + button.dataset.title + '（校园网登录查看）'};
      try {
        if (!navigator.share || (navigator.canShare && !navigator.canShare(payload))) {
          feedback('当前浏览器无法打开系统分享，请复制链接');
          return;
        }
        await navigator.share(payload);
        record('native');
      } catch (error) {
        if (error.name !== 'AbortError') feedback('系统分享未完成，请复制链接');
      }
    });
  }
  for (const button of document.querySelectorAll('[data-copy-link]')) {
    button.addEventListener('click', async () => {
      const input = button.previousElementSibling;
      try {
        await navigator.clipboard.writeText(input.value);
        feedback('已复制链接');
        if (input.value === document.querySelector('[data-native]')?.dataset.url) record('copy');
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
  const fileButton = result.querySelector('[data-native-file]');
  let file;
  fileButton.addEventListener('click', async () => {
    try {
      await navigator.share({files: [file]});
      record('card');
    } catch (error) {
      if (error.name !== 'AbortError') feedback('请手动保存并发送图片');
    }
  });
  save.addEventListener('click', () => record('card'));
  download.addEventListener('click', () => preview(true));
  const previewButton = document.querySelector('[data-preview-card]');
  previewButton.addEventListener('click', () => preview(false));
  async function preview(autoDownload) {
    previewButton.disabled = true;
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
      fileButton.hidden = true;
      if (navigator.share && navigator.canShare && window.File) {
        const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
        if (blob) {
          file = new File([blob], save.download, {type: 'image/png'});
          fileButton.hidden = !navigator.canShare({files: [file]});
        }
      }
      result.showModal();
      if (autoDownload) save.click();
    } catch {
      feedback('卡片生成失败，请刷新重试或复制链接');
    } finally {
      download.disabled = false;
      previewButton.disabled = false;
    }
  }
})();
