'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const api = require(path.join(__dirname, '../site_app/static/discussion-keys.js'));

const PREV = '/discussions/102?window=1&order=oldest&author=all&before=4';
const NEXT = '/discussions/102?window=1&order=oldest&author=all&after=24';

function context(extra = {}) {
  return {prevHref: PREV, nextHref: NEXT, editable: false, hasSelection: false, ...extra};
}

function key(key, extra = {}) {
  return {key, defaultPrevented: false, isComposing: false, keyCode: 0,
    altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, repeat: false, ...extra};
}

test('left and right map to the existing pager links', () => {
  assert.equal(api.decide(key('ArrowLeft'), context()), PREV);
  assert.equal(api.decide(key('ArrowRight'), context()), NEXT);
  assert.equal(api.decide(key('ArrowUp'), context()), null);
  assert.equal(api.decide(key('a'), context()), null);
});

test('missing pager links and non-local hrefs are ignored', () => {
  assert.equal(api.decide(key('ArrowLeft'), context({prevHref: null})), null);
  assert.equal(api.decide(key('ArrowRight'), context({nextHref: undefined})), null);
  assert.equal(api.decide(key('ArrowRight'), context({nextHref: 'javascript:alert(1)'})), null);
  assert.equal(api.decide(key('ArrowRight'), context({nextHref: 'https://evil.example/'})), null);
  assert.equal(api.decide(key('ArrowRight'), context({nextHref: '/'})), null);
});

test('editing, selection, modifiers, composition and key repeat are never captured', () => {
  assert.equal(api.decide(key('ArrowLeft'), context({editable: true})), null);
  assert.equal(api.decide(key('ArrowLeft'), context({hasSelection: true})), null);
  for (const modifier of ['altKey', 'ctrlKey', 'metaKey', 'shiftKey', 'repeat']) {
    assert.equal(api.decide(key('ArrowLeft', {[modifier]: true}), context()), null, modifier);
  }
  assert.equal(api.decide(key('ArrowLeft', {isComposing: true}), context()), null);
  assert.equal(api.decide(key('ArrowLeft', {keyCode: 229}), context()), null);
  assert.equal(api.decide(key('ArrowLeft', {defaultPrevented: true}), context()), null);
});

test('contextFrom treats inputs, textareas, selects and contenteditable as editing', () => {
  const selection = {isCollapsed: true, toString: () => ''};
  const doc = {getSelection: () => selection};
  for (const selector of ['input', 'textarea', 'select']) {
    const element = {nodeType: 1, isContentEditable: false,
      closest: value => value === 'input, textarea, select' ? {nodeName: selector.toUpperCase()} : null};
    assert.equal(api.contextFrom(doc, element).editable, true, selector);
  }
  const editable = {nodeType: 1, isContentEditable: true, closest: () => null};
  assert.equal(api.contextFrom(doc, editable).editable, true);
  const plain = {nodeType: 1, isContentEditable: false, closest: () => null};
  assert.deepEqual(api.contextFrom(doc, plain), {editable: false, hasSelection: false});
  const selected = {getSelection: () => ({isCollapsed: false, toString: () => '已选文字'})};
  assert.equal(api.contextFrom(selected, plain).hasSelection, true);
  const broken = {getSelection: () => { throw new Error('denied'); }};
  assert.equal(api.contextFrom(broken, plain).hasSelection, false);
});

test('hrefFor reads the last pager and ignores spans', () => {
  const nav = anchors => ({querySelectorAll: () => anchors});
  const anchor = (text, href) => ({textContent: text, getAttribute: () => href});
  const navs = [
    nav([anchor('上一段', PREV), anchor('下一段', NEXT)]),
    nav([anchor('上一段', PREV + '&copy=1'), anchor('下一段', NEXT + '&copy=1')])
  ];
  assert.equal(api.hrefFor(navs, '上一段'), PREV + '&copy=1');
  assert.equal(api.hrefFor(navs, '下一段'), NEXT + '&copy=1');
  assert.equal(api.hrefFor([nav([{textContent: '上一段', getAttribute: () => null}])], '上一段'), null);
  assert.equal(api.hrefFor([], '上一段'), null);
});

test('start binds once, hints every pager with links and navigates only through decide', () => {
  const listeners = [];
  const added = [];
  const makeHint = () => ({className: '', textContent: '', title: '', attrs: {},
    setAttribute(name, value) { this.attrs[name] = value; },
    getAttribute(name) { return this.attrs[name] || null; }});
  const makeNav = () => {
    const pager = {
      attrs: {},
      querySelector(selector) {
        if (selector === 'a[href]') return {getAttribute: () => PREV};
        return null;
      },
      querySelectorAll(selector) {
        if (selector !== 'a[href]') return [];
        return [
          {textContent: '首段', getAttribute: () => '/discussions/102?window=1'},
          {textContent: '上一段', getAttribute: () => PREV},
          {textContent: '下一段', getAttribute: () => NEXT}
        ];
      },
      setAttribute(name, value) { this.attrs[name] = value; },
      getAttribute(name) { return this.attrs[name] || null; },
      appendChild(node) { added.push(node); }
    };
    return pager;
  };
  const navs = [makeNav(), makeNav()];
  const doc = {
    querySelectorAll: selector => selector === 'nav.discussion-pager' ? navs : [],
    getSelection: () => ({isCollapsed: true, toString: () => ''}),
    createElement: makeHint,
    addEventListener: (name, handler) => listeners.push([name, handler]),
    defaultView: {location: {assign(url) { doc.assigned = url; }}}
  };
  assert.deepEqual(api.start(doc), {prevHref: PREV, nextHref: NEXT});
  assert.equal(added.length, 2, 'each pager with links gets one hint');
  assert.equal(added[0].textContent, '← → 翻段');
  assert.equal(added[0].attrs['aria-hidden'], 'true');
  assert.equal(navs[0].attrs['aria-keyshortcuts'], 'ArrowLeft ArrowRight');
  assert.equal(navs[1].attrs['aria-keyshortcuts'], 'ArrowLeft ArrowRight');
  assert.equal(listeners.length, 1);
  const [, handler] = listeners[0];

  let prevented = 0;
  handler({key: 'ArrowRight', target: null, defaultPrevented: false, isComposing: false, keyCode: 0,
    altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, repeat: false,
    preventDefault() { prevented++; }});
  assert.equal(doc.assigned, NEXT);
  assert.equal(prevented, 1);

  handler({key: 'ArrowLeft', target: {nodeType: 1, isContentEditable: true, closest: () => null},
    defaultPrevented: false, isComposing: false, keyCode: 0,
    altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, repeat: false,
    preventDefault() { prevented++; }});
  assert.equal(doc.assigned, NEXT, 'contenteditable keeps native caret movement');
  assert.equal(prevented, 1);
});
