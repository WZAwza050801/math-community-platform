/* L189 W8-07：在 Node 里用最小 DOM 假件驱动真实 editor-media.js。
 * 运行：node tests/media_consent.test.mjs
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SCRIPT = fs.readFileSync(path.join(HERE, '../site_app/static/editor-media.js'), 'utf8');

function makeElement(tag) {
  const listeners = {};
  const attrs = {};
  const node = {
    tagName: tag.toUpperCase(),
    children: [],
    parentNode: null,
    removed: false,
    attrs,
    listeners,
    className: '',
    setAttribute(name, value) { attrs[name] = String(value); },
    getAttribute(name) { return name in attrs ? attrs[name] : null; },
    hasAttribute(name) { return name in attrs; },
    removeAttribute(name) { delete attrs[name]; },
    addEventListener(name, handler) { listeners[name] = handler; },
    focus() { fakeDoc.activeElement = node; },
    remove() { node.removed = true; if (node.parentNode) node.parentNode.children = node.parentNode.children.filter(c => c !== node); },
    append(child) { child.parentNode = node; node.children.push(child); },
    replaceWith(next) {
      if (!node.parentNode) return;
      const siblings = node.parentNode.children;
      const index = siblings.indexOf(node);
      siblings[index] = next;
      next.parentNode = node.parentNode;
      node.parentNode = null;
      node.removed = true;
    },
    before(next) {
      if (!node.parentNode) return;
      const siblings = node.parentNode.children;
      siblings.splice(siblings.indexOf(node), 0, next);
      next.parentNode = node.parentNode;
    },
    closest(selector) {
      // 只实现本脚本用到的两个选择器，逐个尝试逗号分段。
      const matches = (candidate, part) => {
        part = part.trim();
        if (part === '[data-load-media]') return 'data-load-media' in candidate.attrs;
        if (part === '[data-bili-player]') return 'data-bili-player' in candidate.attrs;
        if (part === '[data-external-media]') return 'data-external-media' in candidate.attrs;
        return false;
      };
      const parts = selector.split(',');
      let current = node;
      while (current) {
        if (parts.some(part => matches(current, part))) return current;
        current = current.parentNode;
      }
      return null;
    },
    querySelector(selector) {
      const match = child => {
        if (selector === '.external-media-status') return child.className === 'meta external-media-status';
        if (selector === '.external-media-link') return child.tagName === 'A' && child.className === 'external-media-link';
        return false;
      };
      const walk = list => {
        for (const child of list) {
          if (match(child)) return child;
          const deeper = walk(child.children);
          if (deeper) return deeper;
        }
        return null;
      };
      return walk(node.children);
    },
    querySelectorAll() { return []; },
  };
  // dataset 与 data-* 属性双向对应，和真实 DOM 一致。
  node.dataset = new Proxy({}, {
    get(_, key) {
      if (typeof key !== 'string') return undefined;
      return attrs['data-' + key.replace(/[A-Z]/g, c => '-' + c.toLowerCase())];
    },
    set(_, key, value) {
      attrs['data-' + key.replace(/[A-Z]/g, c => '-' + c.toLowerCase())] = String(value);
      return true;
    },
    has(_, key) {
      return 'data-' + String(key).replace(/[A-Z]/g, c => '-' + c.toLowerCase()) in attrs;
    },
  });
  return node;
}

const fakeDoc = {
  activeElement: null,
  listeners: {},
  createElement(tag) { return makeElement(tag); },
  addEventListener(name, handler) { fakeDoc.listeners[name] = handler; },
};

function host() {
  const sandbox = {
    URL,
    location: {href: 'https://community.test/discussions/102'},
    document: fakeDoc,
    console,
  };
  vm.runInNewContext(SCRIPT, sandbox, {filename: 'editor-media.js'});
  return sandbox;
}

function click(element) {
  fakeDoc.listeners.click({target: element});
}

/* 视频：[同意加载] → 才创建 <video>，并且保留状态提示与链接。 */
function videoFlow() {
  const sandbox = host();
  const container = makeElement('span');
  container.setAttribute('data-external-media', 'video');
  const button = makeElement('button');
  button.dataset.loadMedia = 'video';
  button.dataset.mediaSrc = 'https://example.org/a.mp4';
  button.dataset.mediaLabel = '推导视频';
  const link = makeElement('a');
  link.className = 'external-media-link';
  link.setAttribute('href', 'https://example.org/a.mp4');
  const status = makeElement('span');
  status.className = 'meta external-media-status';
  container.append(button);
  container.append(link);
  container.append(status);

  assert.equal(container.children.filter(c => c.tagName === 'VIDEO').length, 0, '未同意前不得创建播放器');
  click(button);
  const media = container.children.find(c => c.tagName === 'VIDEO');
  assert.ok(media, '同意后应创建 video');
  assert.equal(media.src, 'https://example.org/a.mp4');
  assert.equal(media.controls, true);
  assert.equal(media.getAttribute('aria-label'), '推导视频');
  assert.equal(button.removed, true, '同意按钮应被替换');
  assert.ok(status.textContent.includes('已按你的选择加载'), status.textContent);
  assert.equal(link.parentNode, container, '直接链接必须保留');
  assert.equal(fakeDoc.activeElement, media, '焦点应移到播放器');
  assert.ok(sandbox);
}

/* 非 http(s) 地址不得被用来创建播放器。 */
function rejectsUnsafeSource() {
  host();
  const container = makeElement('span');
  container.setAttribute('data-external-media', 'audio');
  const button = makeElement('button');
  button.dataset.loadMedia = 'audio';
  button.dataset.mediaSrc = 'javascript:alert(1)';
  container.append(button);
  click(button);
  assert.equal(container.children.filter(c => c.tagName === 'AUDIO').length, 0);
  assert.equal(button.removed, false);
}

/* 加载失败：移除媒体、保留链接、提示可读、焦点回到链接。 */
function failureKeepsLinkAndFocus() {
  host();
  const container = makeElement('span');
  container.setAttribute('data-external-media', 'video');
  const button = makeElement('button');
  button.dataset.loadMedia = 'video';
  button.dataset.mediaSrc = 'https://example.org/gone.mp4';
  button.dataset.mediaLabel = '已撤下视频';
  const link = makeElement('a');
  link.className = 'external-media-link';
  const status = makeElement('span');
  status.className = 'meta external-media-status';
  container.append(button);
  container.append(link);
  container.append(status);
  click(button);
  const media = container.children.find(c => c.tagName === 'VIDEO');
  assert.ok(media);
  media.listeners.error({});
  assert.equal(media.removed, true, '失败后应移除播放器');
  assert.ok(status.textContent.includes('无法加载'), status.textContent);
  assert.ok(status.textContent.includes('链接'), status.textContent);
  assert.equal(fakeDoc.activeElement, link, '焦点应回到链接');
}

/* B 站：只接受 player.bilibili.com/player.html 且参数合法。 */
function biliFlow() {
  host();
  const container = makeElement('span');
  container.setAttribute('data-external-media', 'bili');
  const button = makeElement('button');
  button.setAttribute('data-bili-player',
    'https://player.bilibili.com/player.html?bvid=BV1bU4y1c7it&page=2&autoplay=0');
  const link = makeElement('a');
  link.className = 'external-media-link';
  container.append(button);
  container.append(link);
  click(button);
  const frame = container.children.find(c => c.tagName === 'IFRAME');
  assert.ok(frame, '同意后应创建 iframe');
  assert.ok(frame.src.startsWith('https://player.bilibili.com/player.html?bvid=BV1bU4y1c7it&page=2'));
  assert.equal(frame.getAttribute('sandbox'), 'allow-scripts allow-same-origin allow-presentation');
  assert.equal(button.removed, true);
  assert.equal(link.parentNode, container, 'B 站官方链接必须保留');
}

function biliRejectsForeignHost() {
  host();
  const container = makeElement('span');
  container.setAttribute('data-external-media', 'bili');
  const button = makeElement('button');
  button.setAttribute('data-bili-player',
    'https://evil.example/player.html?bvid=BV1bU4y1c7it&page=2');
  container.append(button);
  click(button);
  assert.equal(container.children.filter(c => c.tagName === 'IFRAME').length, 0);
}

function biliRejectsBadPage() {
  host();
  const container = makeElement('span');
  container.setAttribute('data-external-media', 'bili');
  const button = makeElement('button');
  button.setAttribute('data-bili-player',
    'https://player.bilibili.com/player.html?bvid=BV1bU4y1c7it&page=0');
  container.append(button);
  click(button);
  assert.equal(container.children.filter(c => c.tagName === 'IFRAME').length, 0);
}

function disabledButtonDoesNothing() {
  host();
  const container = makeElement('span');
  container.setAttribute('data-external-media', 'video');
  const button = makeElement('button');
  button.dataset.loadMedia = 'video';
  button.dataset.mediaSrc = 'https://example.org/a.mp4';
  button.disabled = true;
  container.append(button);
  click(button);
  assert.equal(container.children.filter(c => c.tagName === 'VIDEO').length, 0);
}

const tests = [
  ['video is created only after consent', videoFlow],
  ['unsafe source is rejected', rejectsUnsafeSource],
  ['load failure keeps the link and moves focus', failureKeepsLinkAndFocus],
  ['bilibili player loads only after consent', biliFlow],
  ['foreign host is rejected', biliRejectsForeignHost],
  ['invalid page number is rejected', biliRejectsBadPage],
  ['disabled button is inert', disabledButtonDoesNothing],
];

let passed = 0;
for (const [name, run] of tests) {
  run();
  passed += 1;
  console.log('ok - ' + name);
}
console.log(`media consent: ${passed} passed`);
