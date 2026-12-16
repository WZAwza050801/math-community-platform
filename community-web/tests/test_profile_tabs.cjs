'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const api = require(path.join(__dirname, '../site_app/static/profile-tabs.js'));

function makeElement(tag, { dataset = {}, textContent = '', hidden = false } = {}) {
  const listeners = {};
  const attributes = {};
  const element = {
    tagName: tag.toUpperCase(),
    dataset,
    textContent,
    hidden,
    value: '',
    addEventListener(type, handler) {
      if (!listeners[type]) listeners[type] = [];
      listeners[type].push(handler);
    },
    dispatch(type, event = {}) {
      for (const handler of listeners[type] || []) handler(Object.assign({ type, target: element }, event));
    },
    setAttribute(name, value) {
      attributes[name] = String(value);
    },
    getAttribute(name) {
      return Object.prototype.hasOwnProperty.call(attributes, name) ? attributes[name] : null;
    },
    querySelector(selector) {
      return this.children ? this.children[selector] || null : null;
    },
    querySelectorAll(selector) {
      if (!this.childLists) return [];
      return this.childLists[selector] || [];
    }
  };
  return element;
}

function makeDoc({ rows = [], filters = [], search = true, noMatch = true, status = true } = {}) {
  const list = makeElement('div');
  list.childLists = { '[data-profile-kind]': rows };
  const filterBox = makeElement('div', { hidden: true });
  filterBox.childLists = { '[data-profile-filter]': filters };
  filterBox.children = {};
  if (search) filterBox.children['[data-profile-search]'] = makeElement('input');
  const match = noMatch ? makeElement('p', { hidden: true }) : null;
  const live = status ? makeElement('p') : null;
  return {
    readyState: 'complete',
    elements: { list, filterBox, match, live },
    querySelector(selector) {
      if (selector === '[data-profile-list]') return list;
      if (selector === '[data-profile-no-match]') return match;
      if (selector === '[data-profile-filter-status]') return live;
      return null;
    },
    querySelectorAll(selector) {
      if (selector === '[data-profile-filters]') return [filterBox];
      return [];
    }
  };
}

test('rowMatches filters by kind and case-insensitive text', () => {
  const topic = makeElement('div', { dataset: { profileKind: 'topic' }, textContent: '紧性假设是否还能省去 主题' });
  const reply = makeElement('div', { dataset: { profileKind: 'reply' }, textContent: '可数选择公理的等价形式 回复 · 4 楼' });
  assert.equal(api.rowMatches(topic, 'all', ''), true);
  assert.equal(api.rowMatches(reply, 'all', ''), true);
  assert.equal(api.rowMatches(topic, 'topic', ''), true);
  assert.equal(api.rowMatches(reply, 'topic', ''), false);
  assert.equal(api.rowMatches(reply, 'reply', ''), true);
  assert.equal(api.rowMatches(reply, 'all', ' 公理 '), true);
  assert.equal(api.rowMatches(reply, 'all', '紧性'), false);
  assert.equal(api.rowMatches(topic, 'topic', '紧性'), true);
});

test('start reveals filters and filters rows by kind button', () => {
  const rows = [
    makeElement('div', { dataset: { profileKind: 'topic' }, textContent: '主题一' }),
    makeElement('div', { dataset: { profileKind: 'reply' }, textContent: '回复一' }),
    makeElement('div', { dataset: { profileKind: 'reply' }, textContent: '回复二' })
  ];
  const buttons = [
    makeElement('button', { dataset: { profileFilter: 'all' } }),
    makeElement('button', { dataset: { profileFilter: 'topic' } }),
    makeElement('button', { dataset: { profileFilter: 'reply' } })
  ];
  buttons[0].setAttribute('aria-pressed', 'true');
  buttons[1].setAttribute('aria-pressed', 'false');
  buttons[2].setAttribute('aria-pressed', 'false');
  const doc = makeDoc({ rows, filters: buttons });
  assert.equal(api.start(doc), 1);
  assert.equal(doc.elements.filterBox.hidden, false);
  assert.equal(rows.every(row => row.hidden === false), true);

  buttons[1].dispatch('click');
  assert.deepEqual(rows.map(row => row.hidden), [false, true, true]);
  assert.equal(buttons[1].getAttribute('aria-pressed'), 'true');
  assert.equal(buttons[0].getAttribute('aria-pressed'), 'false');
  assert.equal(doc.elements.live.textContent, '显示 1 条');
  assert.equal(doc.elements.match.hidden, true);

  buttons[2].dispatch('click');
  assert.deepEqual(rows.map(row => row.hidden), [true, false, false]);
  assert.equal(doc.elements.live.textContent, '显示 2 条');
});

test('search combines with kind and shows no-match copy, Escape resets query', () => {
  const rows = [
    makeElement('div', { dataset: { profileKind: 'topic' }, textContent: '紧性假设是否还能省去' }),
    makeElement('div', { dataset: { profileKind: 'reply' }, textContent: '零点分布的一个反例' })
  ];
  const buttons = [
    makeElement('button', { dataset: { profileFilter: 'all' } }),
    makeElement('button', { dataset: { profileFilter: 'topic' } }),
    makeElement('button', { dataset: { profileFilter: 'reply' } })
  ];
  const doc = makeDoc({ rows, filters: buttons });
  api.start(doc);
  const search = doc.elements.filterBox.children['[data-profile-search]'];
  search.value = '反例';
  search.dispatch('input');
  assert.deepEqual(rows.map(row => row.hidden), [true, false]);
  assert.equal(doc.elements.live.textContent, '显示 1 条');

  buttons[1].dispatch('click');
  assert.deepEqual(rows.map(row => row.hidden), [true, true]);
  assert.equal(doc.elements.match.hidden, false);
  assert.equal(doc.elements.match.textContent, '没有匹配的内容。');
  assert.equal(doc.elements.live.textContent, '');

  search.dispatch('keydown', { key: 'Escape' });
  assert.equal(search.value, '');
  assert.deepEqual(rows.map(row => row.hidden), [false, true]);
  assert.equal(doc.elements.match.hidden, true);

  buttons[2].dispatch('click');
  assert.deepEqual(rows.map(row => row.hidden), [true, false]);
  assert.equal(doc.elements.match.hidden, true);
});

test('empty contribution list keeps filters hidden and changes nothing', () => {
  const buttons = [makeElement('button', { dataset: { profileFilter: 'all' } })];
  const doc = makeDoc({ rows: [], filters: buttons });
  assert.equal(api.start(doc), 0);
  assert.equal(doc.elements.filterBox.hidden, true);
});
