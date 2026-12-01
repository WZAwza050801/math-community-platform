(() => {
  const form = document.querySelector('[data-avatar-form]');
  if (!form) return;
  const file = form.querySelector('[data-avatar-file]');
  const canvas = form.querySelector('[data-avatar-preview]');
  const status = form.querySelector('[data-avatar-status]');
  const controls = form.querySelectorAll('[data-avatar-crop]');
  const submit = form.querySelector('button[type="submit"]');
  const image = new Image();
  let objectUrl = null;

  function render() {
    if (!image.naturalWidth || !image.naturalHeight) return;
    const zoom = Number(form.elements.zoom.value);
    const side = Math.floor(Math.min(image.naturalWidth, image.naturalHeight) * 100 / zoom);
    const left = Math.floor((image.naturalWidth - side) * Number(form.elements.cropX.value) / 1000);
    const top = Math.floor((image.naturalHeight - side) * Number(form.elements.cropY.value) / 1000);
    canvas.getContext('2d').drawImage(image, left, top, side, side, 0, 0, 256, 256);
    canvas.hidden = false;
  }
  file.addEventListener('change', () => {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = null;
    canvas.hidden = true;
    const selected = file.files[0];
    if (!selected) { status.textContent = '请选择 PNG 图片。'; return; }
    if (selected.size > 2 * 1024 * 1024) { status.textContent = '图片超过 2 MB，请重新选择。'; return; }
    objectUrl = URL.createObjectURL(selected);
    image.onload = () => {
      if (image.naturalWidth < 160 || image.naturalHeight < 160) {
        status.textContent = '图片宽和高至少为 160 像素。'; return;
      }
      if (image.naturalWidth > 4096 || image.naturalHeight > 4096 || image.naturalWidth * image.naturalHeight > 8000000) {
        status.textContent = '图片尺寸过大，请重新选择。'; return;
      }
      status.textContent = '预览已更新，可调整位置与缩放。';
      render();
    };
    image.onerror = () => { canvas.hidden = true; status.textContent = '无法预览图片，请选择有效的 PNG。'; };
    image.src = objectUrl;
  });
  controls.forEach(control => control.addEventListener('input', render));
  form.addEventListener('submit', event => {
    if (form.dataset.submitting) { event.preventDefault(); return; }
    form.dataset.submitting = '1';
    submit.disabled = true;
    status.textContent = '正在处理头像…';
  });
  window.addEventListener('pagehide', () => { if (objectUrl) URL.revokeObjectURL(objectUrl); });
  window.addEventListener('pageshow', event => {
    if (event.persisted) {
      delete form.dataset.submitting;
      submit.disabled = false;
      status.textContent = '可以继续调整或重新保存头像。';
    }
  });
})();
