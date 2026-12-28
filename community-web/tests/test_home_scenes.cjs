'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const api = require(path.join(__dirname, '../site_app/static/home-scenes.js'));

function storage(initial = {}) {
  const data = {...initial};
  return {data, getItem: key => key in data ? data[key] : null,
    setItem(key, value) { data[key] = String(value); }};
}

function target(extra = {}) {
  const listeners = new Map();
  return Object.assign({
    listeners,
    addEventListener(name, fn) {
      if (!listeners.has(name)) listeners.set(name, new Set());
      listeners.get(name).add(fn);
    },
    removeEventListener(name, fn) { if (listeners.has(name)) listeners.get(name).delete(fn); },
    emit(name, event = {}) { for (const fn of [...(listeners.get(name) || [])]) fn(event); },
    listenerCount() { return [...listeners.values()].reduce((sum, items) => sum + items.size, 0); }
  }, extra);
}

function fixture(options = {}) {
  const doc = target({hidden: false});
  const win = target({
    devicePixelRatio: 2,
    queue: new Map(), nextFrame: 1,
    requestAnimationFrame(fn) { const id = this.nextFrame++; this.queue.set(id, fn); return id; },
    cancelAnimationFrame(id) { this.queue.delete(id); },
    step(time) { const pending = [...this.queue.values()]; this.queue.clear(); for (const fn of pending) fn(time); }
  });
  const canvas = target({clientWidth: 640, clientHeight: 240, dataset: {}, hidden: false});
  const scene = target({value: 'fluid', disabled: true});
  const mode = target({value: 'fixed', disabled: true});
  const status = {textContent: ''};
  const media = target({matches: false});
  const journal = [];
  const renderers = {};
  for (const id of api.scenes) {
    renderers[id] = () => {
      const renderer = {id, disposed: false,
        resize(width, height, dpr) { journal.push(['resize', id, width, height, dpr]); },
        draw(time) { journal.push(['draw', id, time]); },
        dispose() { this.disposed = true; journal.push(['dispose', id]); }};
      journal.push(['create', id]);
      return renderer;
    };
  }
  const observers = [];
  const controller = api.createController({
    doc, win, canvas, controls: {scene, mode, status}, renderers,
    media, storage: options.storage || storage(),
    observerFactory: fn => { const observer = {fn, disconnects: 0,
      observe() {}, disconnect() { this.disconnects++; }}; observers.push(observer); return observer; },
    rotationMs: 1000
  });
  return {doc, win, canvas, scene, mode, status, media, journal, observers, controller};
}

test('scene preferences accept only eight registered scenes and three modes', () => {
  assert.deepEqual(api.scenes, ['fluid', 'aurora', 'contours', 'flow', 'kaleido', 'lorenz', 'koch', 'galaxy']);
  assert.deepEqual(api.readState(null), {scene: 'fluid', mode: 'fixed'});
  const saved = storage({'community:home:scene': 'koch', 'community:home:scene-mode': 'rotate'});
  assert.deepEqual(api.readState(saved), {scene: 'koch', mode: 'rotate'});
  const invalid = storage({'community:home:scene': 'unknown', 'community:home:scene-mode': 'infinite'});
  assert.deepEqual(api.readState(invalid), {scene: 'fluid', mode: 'fixed'});
});

test('denied storage and denied persistence leave a usable current-page preference', () => {
  const denied = {getItem() { throw new Error('denied'); }, setItem() { throw new Error('denied'); }};
  assert.deepEqual(api.readState(denied), {scene: 'fluid', mode: 'fixed'});
  const f = fixture({storage: denied});
  f.controller.start();
  f.scene.value = 'galaxy';
  f.scene.emit('change');
  assert.equal(f.controller.state().scene, 'galaxy');
  assert.match(f.status.textContent, /仅在当前页面生效/);
  f.controller.destroy();
});

test('fixed scene schedules one shared loop and static mode draws exactly once', () => {
  const f = fixture();
  f.controller.start();
  assert.equal(f.win.queue.size, 1);
  f.win.step(16);
  assert.equal(f.win.queue.size, 1);
  assert.equal(f.journal.filter(row => row[0] === 'draw').length, 2);
  f.mode.value = 'static';
  f.mode.emit('change');
  assert.equal(f.win.queue.size, 0);
  assert.equal(f.journal.filter(row => row[0] === 'draw').length, 3);
  f.win.step(1000);
  assert.equal(f.journal.filter(row => row[0] === 'draw').length, 3);
  f.controller.destroy();
});

test('automatic rotation follows registry order and reduced motion stops rotation', () => {
  const f = fixture({storage: storage({'community:home:scene-mode': 'rotate'})});
  f.controller.start();
  f.win.step(1001);
  assert.equal(f.controller.state().scene, 'fluid', 'first rotate frame only arms the timer');
  f.win.step(2002);
  assert.equal(f.controller.state().scene, 'aurora');
  assert.equal(f.journal.filter(row => row[0] === 'create').length, 2);
  f.media.matches = true;
  f.media.emit('change');
  assert.equal(f.win.queue.size, 0);
  f.win.step(5000);
  assert.equal(f.controller.state().scene, 'aurora');
  f.controller.destroy();
});

test('switching scenes disposes the old renderer and ignores a late frame', () => {
  const f = fixture();
  f.controller.start();
  const late = [...f.win.queue.values()][0];
  f.scene.value = 'lorenz';
  f.scene.emit('change');
  assert.deepEqual(f.journal.filter(row => row[0] === 'dispose'), [['dispose', 'fluid']]);
  const draws = f.journal.length;
  late(500);
  assert.equal(f.journal.length, draws, 'late fluid callback must not draw or schedule');
  assert.equal(f.win.queue.size, 1);
  f.controller.destroy();
});

test('hidden document and offscreen hero cancel frames and release GPU resources', () => {
  const f = fixture();
  f.controller.start();
  f.doc.hidden = true;
  f.doc.emit('visibilitychange');
  assert.equal(f.win.queue.size, 0);
  assert.deepEqual(f.journal.at(-1), ['dispose', 'fluid']);
  f.doc.hidden = false;
  f.doc.emit('visibilitychange');
  assert.equal(f.win.queue.size, 1);
  f.observers[0].fn([{isIntersecting: false}]);
  assert.equal(f.win.queue.size, 0);
  f.observers[0].fn([{isIntersecting: true}]);
  assert.equal(f.win.queue.size, 1);
  f.controller.destroy();
});

test('renderer failure and unavailable WebGL retain static fallback without retry loop', () => {
  const f = fixture();
  f.controller = api.createController({doc: f.doc, win: f.win, canvas: f.canvas,
    controls: {scene: f.scene, mode: f.mode, status: f.status},
    renderers: {fluid() { throw new Error('webgl unavailable'); }}, storage: storage(), media: f.media});
  f.controller.start();
  assert.equal(f.canvas.hidden, true);
  assert.equal(f.canvas.dataset.homeSceneState, 'fallback');
  assert.equal(f.win.queue.size, 0);
  assert.match(f.status.textContent, /静态背景/);
  f.win.step(1000);
  assert.equal(f.win.queue.size, 0);
  f.controller.destroy();
});

test('lost context releases resources and restoration renders only once before resuming', () => {
  const f = fixture();
  f.controller.start();
  let prevented = false;
  f.canvas.emit('webglcontextlost', {preventDefault() { prevented = true; }});
  assert.equal(prevented, true);
  assert.equal(f.win.queue.size, 0);
  assert.equal(f.canvas.hidden, true);
  f.canvas.emit('webglcontextrestored');
  assert.equal(f.canvas.hidden, false);
  assert.equal(f.win.queue.size, 1);
  assert.equal(f.journal.filter(row => row[0] === 'create').length, 2);
  f.controller.destroy();
});

test('cross-tab changes synchronize valid values and clear resets to defaults', () => {
  const store = storage();
  const f = fixture({storage: store});
  f.controller.start();
  store.data['community:home:scene'] = 'kaleido';
  store.data['community:home:scene-mode'] = 'static';
  f.win.emit('storage', {key: 'community:home:scene'});
  assert.deepEqual(f.controller.state(), {scene: 'kaleido', mode: 'static'});
  assert.equal(f.scene.value, 'kaleido');
  assert.equal(f.win.queue.size, 0);
  for (const key of Object.keys(store.data)) delete store.data[key];
  f.win.emit('storage', {key: null});
  assert.deepEqual(f.controller.state(), {scene: 'fluid', mode: 'fixed'});
  f.controller.destroy();
});

test('destroy cancels frame, observer and every event listener', () => {
  const f = fixture();
  f.controller.start();
  f.controller.destroy();
  assert.equal(f.win.queue.size, 0);
  assert.equal(f.observers[0].disconnects, 1);
  assert.equal(f.doc.listenerCount(), 0);
  assert.equal(f.win.listenerCount(), 0);
  assert.equal(f.canvas.listenerCount(), 0);
  assert.equal(f.scene.listenerCount(), 0);
  assert.equal(f.mode.listenerCount(), 0);
  assert.equal(f.media.listenerCount(), 0);
  assert.equal(f.journal.at(-1)[0], 'dispose');
});

test('all eight mathematical renderer factories can be registered independently', () => {
  assert.equal(typeof api.createRenderer, 'function');
  for (const id of api.scenes) assert.equal(typeof api.fragmentShaders[id], 'string');
  assert.equal(new Set(Object.values(api.fragmentShaders)).size, 8);
});
