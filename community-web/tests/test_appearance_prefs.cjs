'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const api = require(path.join(__dirname, '../site_app/static/appearance-prefs.js'));

function makeStorage(initial = {}) {
  const data = Object.assign({}, initial);
  return {
    data,
    getItem: key => (key in data ? data[key] : null),
    setItem: (key, value) => { data[key] = String(value); }
  };
}

function makeNode(name) {
  return {
    hidden: false,
    getAttribute: attribute => (attribute === 'data-home-module' ? name : null)
  };
}

function makeControl(value) {
  return {
    value,
    checked: true,
    disabled: true,
    listeners: {},
    addEventListener(name, handler) { this.listeners[name] = handler; }
  };
}

function makeDoc(options = {}) {
  const density = makeControl('comfortable');
  const skin = makeControl('none');
  const boxes = [makeControl('features'), makeControl('hot'), makeControl('stats')];
  for (const box of boxes) box.checked = true;
  const status = {textContent: ''};
  const modules = [makeNode('stats'), makeNode('features'), makeNode('hot')];
  const doc = {
    documentElement: {dataset: {}},
    readyState: options.readyState || 'complete',
    modules, density, skin, boxes, status,
    domListeners: {},
    querySelector(selector) {
      if (selector === '[data-appearance-density]') return density;
      if (selector === '[data-appearance-skin]') return skin;
      if (selector === '[data-appearance-prefs-status]') return status;
      return null;
    },
    querySelectorAll(selector) {
      if (selector === '[data-home-module]') return modules;
      if (selector === '[data-appearance-home-module]') return boxes;
      return [];
    },
    addEventListener(name, handler) { this.domListeners[name] = handler; }
  };
  return doc;
}

test('invalid stored values fall back and hidden lists are filtered', () => {
  assert.equal(api.pick(api.values.densities, 'compact', 'comfortable'), 'compact');
  assert.equal(api.pick(api.values.densities, 'huge', 'comfortable'), 'comfortable');
  assert.equal(api.pick(api.values.skins, undefined, 'none'), 'none');
  assert.deepEqual(api.parseHidden('hot, stats,hot,nope,  features '), ['hot', 'stats', 'features']);
  assert.deepEqual(api.parseHidden(undefined), []);
  assert.deepEqual(api.parseHidden(''), []);
});

test('readState keeps defaults when storage is missing, broken or invalid', () => {
  assert.deepEqual(api.readState(null), {density: 'comfortable', skin: 'none', hidden: []});
  const broken = {getItem() { throw new Error('denied'); }};
  assert.deepEqual(api.readState(broken), {density: 'comfortable', skin: 'none', hidden: []});
  const storage = makeStorage({
    'community:appearance:density': 'spacious',
    'community:appearance:skin': 'autumn',
    'community:appearance:home': 'stats'
  });
  assert.deepEqual(api.readState(storage), {density: 'spacious', skin: 'autumn', hidden: ['stats']});
  const invalid = makeStorage({
    'community:appearance:density': 'gigantic',
    'community:appearance:skin': 'neon',
    'community:appearance:home': 'hero'
  });
  assert.deepEqual(api.readState(invalid), {density: 'comfortable', skin: 'none', hidden: []});
});

test('applyTo writes datasets and hides only the chosen homepage modules', () => {
  const doc = makeDoc();
  api.applyTo(doc, {density: 'compact', skin: 'summer', hidden: ['hot']});
  assert.equal(doc.documentElement.dataset.density, 'compact');
  assert.equal(doc.documentElement.dataset.skin, 'summer');
  const hidden = doc.modules.filter(node => node.hidden).map(node => node.getAttribute('data-home-module'));
  assert.deepEqual(hidden, ['hot']);
  api.applyTo(doc, {density: 'invalid', skin: 'invalid', hidden: ['nope', 'stats']});
  assert.equal(doc.documentElement.dataset.density, 'comfortable');
  assert.equal(doc.documentElement.dataset.skin, 'none');
  assert.deepEqual(doc.modules.filter(node => node.hidden).map(node => node.getAttribute('data-home-module')), ['stats']);
});

test('start applies saved state before paint and enables the controls once', () => {
  const storage = makeStorage({
    'community:appearance:density': 'spacious',
    'community:appearance:skin': 'winter',
    'community:appearance:home': 'features'
  });
  const doc = makeDoc();
  const result = api.start(doc, {localStorage: storage, addEventListener() {}});
  assert.equal(doc.documentElement.dataset.density, 'spacious');
  assert.equal(doc.documentElement.dataset.skin, 'winter');
  assert.equal(doc.density.value, 'spacious');
  assert.equal(doc.skin.value, 'winter');
  assert.deepEqual(doc.boxes.map(box => box.checked), [false, true, true]);
  assert.equal(doc.density.disabled, false);
  assert.equal(doc.skin.disabled, false);
  assert.equal(doc.boxes.every(box => box.disabled === false), true);
  assert.deepEqual(result.state(), {density: 'spacious', skin: 'winter', hidden: ['features']});
});

test('changing density, skin and homepage boxes persists and re-applies', () => {
  const storage = makeStorage();
  const doc = makeDoc();
  api.start(doc, {localStorage: storage, addEventListener() {}});

  doc.density.value = 'compact';
  doc.density.listeners.change();
  assert.equal(doc.documentElement.dataset.density, 'compact');
  assert.equal(storage.data['community:appearance:density'], 'compact');
  assert.equal(doc.status.textContent, '行距密度已保存到本浏览器。');

  doc.skin.value = 'spring';
  doc.skin.listeners.change();
  assert.equal(doc.documentElement.dataset.skin, 'spring');
  assert.equal(storage.data['community:appearance:skin'], 'spring');

  const hot = doc.boxes.find(box => box.value === 'hot');
  hot.checked = false;
  hot.listeners.change();
  assert.equal(doc.modules.find(node => node.getAttribute('data-home-module') === 'hot').hidden, true);
  assert.equal(storage.data['community:appearance:home'], 'hot');
  assert.equal(doc.status.textContent, '首页显示设置已保存到本浏览器。');

  hot.checked = true;
  hot.listeners.change();
  assert.equal(doc.modules.find(node => node.getAttribute('data-home-module') === 'hot').hidden, false);
  assert.equal(storage.data['community:appearance:home'], '');
});

test('storage unavailable still applies choices for the current page and says so', () => {
  const doc = makeDoc();
  api.start(doc, {localStorage: {getItem() { throw new Error('denied'); }, setItem() { throw new Error('denied'); }},
    addEventListener() {}});
  doc.density.value = 'spacious';
  doc.density.listeners.change();
  assert.equal(doc.documentElement.dataset.density, 'spacious');
  assert.equal(doc.status.textContent, '仅在当前页面生效；浏览器存储不可用。');
});

test('deferred start re-applies homepage modules once the body is parsed', () => {
  const storage = makeStorage({'community:appearance:home': 'hot'});
  const doc = makeDoc({readyState: 'loading'});
  // 模拟脚本在 head 执行时正文尚未解析：此时查不到任何模块节点
  const realQuery = doc.querySelectorAll;
  let bodyReady = false;
  doc.querySelectorAll = selector => (selector === '[data-home-module]' && !bodyReady) ? [] : realQuery(selector);
  api.start(doc, {localStorage: storage, addEventListener() {}});
  assert.equal(doc.documentElement.dataset.density, 'comfortable');
  assert.equal(doc.modules.every(node => node.hidden === false), true, 'head-time run cannot see body modules');
  // 正文解析完成后再应用一次，模块按存储隐藏
  bodyReady = true;
  doc.domListeners.DOMContentLoaded();
  assert.equal(doc.modules.find(node => node.getAttribute('data-home-module') === 'hot').hidden, true);
  assert.equal(doc.modules.find(node => node.getAttribute('data-home-module') === 'stats').hidden, false);
});

test('cross-tab storage events resync and unrelated keys are ignored', () => {
  const storage = makeStorage({'community:appearance:density': 'compact'});
  const doc = makeDoc();
  const listeners = {};
  api.start(doc, {localStorage: storage, addEventListener(name, handler) { listeners[name] = handler; }});
  assert.equal(doc.documentElement.dataset.density, 'compact');
  listeners.storage({key: 'something-else'});
  assert.equal(doc.documentElement.dataset.density, 'compact');
  storage.data['community:appearance:density'] = 'spacious';
  storage.data['community:appearance:home'] = 'stats';
  listeners.storage({key: 'community:appearance:density'});
  assert.equal(doc.documentElement.dataset.density, 'spacious');
  assert.equal(doc.modules.find(node => node.getAttribute('data-home-module') === 'stats').hidden, true);
  for (const key of Object.keys(storage.data)) delete storage.data[key];  // key === null 表示整库被清空
  listeners.storage({key: null});
  assert.equal(doc.documentElement.dataset.density, 'comfortable');
  assert.equal(doc.modules.every(node => node.hidden === false), true);
});
