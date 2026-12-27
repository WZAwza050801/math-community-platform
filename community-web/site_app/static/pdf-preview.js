const root = document.querySelector('[data-pdf-preview]');
const status = root.querySelector('[data-pdf-status]');
const previous = root.querySelector('[data-pdf-previous]');
const next = root.querySelector('[data-pdf-next]');
const smaller = root.querySelector('[data-pdf-smaller]');
const larger = root.querySelector('[data-pdf-larger]');
const zoomLabel = root.querySelector('[data-pdf-zoom]');
const pageLabel = root.querySelector('[data-pdf-page]');
const canvas = root.querySelector('[data-pdf-canvas]');
const container = root.querySelector('[data-pdf-container]');
const sheet = root.querySelector('[data-pdf-sheet]');
let textLayerElement = root.querySelector('[data-pdf-text-layer]');
const filename = root.querySelector('.filename');
const controls = root.querySelector('.controls');
const retry = root.querySelector('[data-pdf-retry]');
const url = root.dataset.pdfUrl;
const roomFile = /^\/account\/spaces\/[a-f0-9]{24}\/files\/[a-f0-9]{24}\/download$/.test(url);
let documentPdf = null;
let currentPage = 1;
let requestedPage = 1;
let zoom = 1;
let busy = false;
let generation = 0;
let needsRefresh = false;
let renderTask = null;
let textTask = null;
let pdfjs = null;
let permissionRequest = null;
let pageActive = true;

function hideSensitive() {
  filename.hidden = true;
  controls.hidden = true;
  container.hidden = true;
  canvas.width = 0;
  canvas.height = 0;
  textLayerElement.replaceChildren();
}

function fail(message) {
  canvas.width = 0;
  canvas.height = 0;
  textLayerElement.replaceChildren();
  previous.disabled = true;
  next.disabled = true;
  smaller.disabled = true;
  larger.disabled = true;
  status.textContent = message;
}

async function renderPage(number) {
  if (busy || !documentPdf || !pageActive || document.visibilityState !== 'visible') {
    needsRefresh = true;
    return;
  }
  requestedPage = number;
  needsRefresh = false;
  busy = true;
  const current = ++generation;
  let page = null;
  let authorized = false;
  previous.disabled = true;
  next.disabled = true;
  smaller.disabled = true;
  larger.disabled = true;
  status.textContent = '正在加载页面…';
  retry.hidden = true;
  textLayerElement.replaceChildren();
  try {
    const controller = new AbortController();
    permissionRequest = controller;
    const timeout = setTimeout(() => controller.abort(), 10000);
    let permission;
    try {
      permission = await fetch(roomFile ? location.pathname + '/check' : location.pathname, {credentials: 'same-origin', cache: 'no-store', signal: controller.signal});
    } finally {
      clearTimeout(timeout);
      if (permissionRequest === controller) permissionRequest = null;
    }
    if (current !== generation) return;
    if (!permission.ok) throw new Error([401, 403, 404].includes(permission.status) ? 'permission' : 'network');
    if (roomFile) {
      if (permission.redirected || (await permission.json()).handle !== root.closest('[data-private-owner]').dataset.privateOwner) {
        throw new Error('permission');
      }
      if (current !== generation) return;
    }
    authorized = true;
    page = await documentPdf.getPage(number);
    if (current !== generation) return;
    const base = page.getViewport({scale: 1});
    if (!Number.isFinite(base.width) || !Number.isFinite(base.height) || base.width <= 0 || base.height <= 0) throw new Error('invalid page');
    const rootStyle = getComputedStyle(root);
    const availableWidth = root.clientWidth - (parseFloat(rootStyle.paddingLeft) || 0) - (parseFloat(rootStyle.paddingRight) || 0);
    const width = Math.max(200, Math.min(container.clientWidth || availableWidth || 600, 1600));
    const scale = Math.min(width * zoom / base.width, Math.sqrt(6000000 / (base.width * base.height)), 3);
    const viewport = page.getViewport({scale});
    const pixelScale = Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(6000000 / (viewport.width * viewport.height)));
    canvas.width = Math.max(1, Math.floor(viewport.width * pixelScale));
    canvas.height = Math.max(1, Math.floor(viewport.height * pixelScale));
    canvas.style.width = `${viewport.width}px`;
    canvas.style.height = `${viewport.height}px`;
    sheet.style.width = `${viewport.width}px`;
    sheet.style.height = `${viewport.height}px`;
    const context = canvas.getContext('2d', {alpha: false});
    renderTask = page.render({canvasContext: context, viewport, transform: [pixelScale, 0, 0, pixelScale, 0, 0], annotationMode: 0});
    await renderTask.promise;
    if (current !== generation) return;
    let textError = false;
    try {
      const layer = document.createElement('div');
      layer.className = 'textLayer';
      layer.setAttribute('data-pdf-text-layer', '');
      layer.setAttribute('aria-label', 'PDF 页面文字');
      layer.style.setProperty('--total-scale-factor', viewport.scale);
      textTask = new pdfjs.TextLayer({textContentSource: page.streamTextContent(), container: layer, viewport});
      await textTask.render();
      if (current !== generation) return;
      textLayerElement.replaceWith(layer);
      textLayerElement = layer;
    } catch (_) {
      if (current !== generation) return;
      textError = true;
    } finally {
      textTask = null;
    }
    currentPage = number;
    pageLabel.textContent = `第 ${number} / ${documentPdf.numPages} 页`;
    previous.disabled = number <= 1;
    next.disabled = number >= documentPdf.numPages;
    smaller.disabled = zoom <= .75;
    larger.disabled = zoom >= 2.5;
    zoomLabel.textContent = `${Math.round(viewport.width / width * 100)}%`;
    status.textContent = textError ? '页面文字暂时无法选择，仍可查看或下载原文件。' : '';
    filename.hidden = false;
    controls.hidden = false;
    container.hidden = false;
  } catch (error) {
    if (current !== generation) return;
    if (authorized) { filename.hidden = false; controls.hidden = false; }
    else hideSensitive();
    fail(error.message === 'permission' ? '附件已不可访问，请返回原讨论核对。' :
         authorized ? '此页面暂时无法预览，可以下载原文件。' : '暂时无法核对附件权限，请重试。');
    retry.hidden = false;
  } finally {
    if (page) page.cleanup();
    renderTask = null;
    busy = false;
    if (needsRefresh && pageActive && document.visibilityState === 'visible' && documentPdf) void renderPage(requestedPage);
  }
}

previous.addEventListener('click', () => { void renderPage(currentPage - 1); });
next.addEventListener('click', () => { void renderPage(currentPage + 1); });
smaller.addEventListener('click', () => { zoom = Math.max(.75, zoom - .25); void renderPage(currentPage); });
larger.addEventListener('click', () => { zoom = Math.min(2.5, zoom + .25); void renderPage(currentPage); });
function invalidate() {
  generation += 1;
  hideSensitive();
  retry.hidden = true;
  status.textContent = '正在核对附件访问权限…';
  needsRefresh = true;
  if (permissionRequest) permissionRequest.abort();
  if (renderTask) renderTask.cancel();
  if (textTask) textTask.cancel();
}
function recheck() {
  invalidate();
  if (pageActive && document.visibilityState === 'visible' && documentPdf && !busy) void renderPage(requestedPage);
}
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible') recheck();
  else invalidate();
});
window.addEventListener('pagehide', () => { pageActive = false; invalidate(); });
window.addEventListener('pageshow', event => { pageActive = true; if (event.persisted) recheck(); });
window.addEventListener('focus', () => { if (pageActive && document.visibilityState === 'visible') recheck(); });
retry.addEventListener('click', () => { if (documentPdf) void renderPage(requestedPage); else void start(); });

async function start() {
  status.textContent = '正在加载 PDF…';
  if (!roomFile && !/^\/api\/v1\/(?:attachments|me\/file-drafts)\/[A-Za-z0-9_-]{1,80}\/content$/.test(url) &&
      !/^\/(?:account|staff)\/(?:replies\/\d+\/\d+|topics\/\d+)\/attachments\/[A-Za-z0-9_-]{1,80}$/.test(url) &&
      !/^\/problems\/[A-Za-z0-9_-]{1,80}\/evidence\/[A-Za-z0-9_-]{1,200}\/content$/.test(url)) {
    fail('资料地址无效。');
    return;
  }
  try {
    pdfjs = await import('/static/vendor/pdfjs/6.5.438/pdf.min.js');
    pdfjs.GlobalWorkerOptions.workerSrc = '/static/vendor/pdfjs/6.5.438/pdf.worker.min.js';
    const loading = pdfjs.getDocument({
      url, withCredentials: true, isEvalSupported: false, enableXfa: false, enableScripting: false, stopAtErrors: true,
      cMapUrl: '/static/vendor/pdfjs/6.5.438/cmaps/', cMapPacked: true,
      standardFontDataUrl: '/static/vendor/pdfjs/6.5.438/standard_fonts/',
      wasmUrl: '/static/vendor/pdfjs/6.5.438/wasm/', canvasMaxAreaInBytes: 16000000,
    });
    documentPdf = await loading.promise;
    const configured = Number(root.dataset.pdfInitialPage || '1');
    const initialPage = Number.isSafeInteger(configured) && configured >= 1 ? configured : 1;
    if (initialPage > documentPdf.numPages) {
      fail('已核目标页不存在；请查看书目信息与定位说明，或下载原文件核对。');
      retry.hidden = false;
      return;
    }
    await renderPage(initialPage);
  } catch (_) {
    fail('PDF 无法预览，文件可能损坏或浏览器不支持；可以下载原文件。');
    retry.hidden = false;
  }
}

void start();
