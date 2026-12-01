import test from 'node:test';
import assert from 'node:assert/strict';
import { parseArgs, assertReady, returned } from './wechat-return-check.mjs';

const state = {
  routes: ['pages/community/index', 'pages/community/detail', 'pages/discussion/detail'],
  keys: ['community.devPort'], origin: 'http://127.0.0.1:8999', appId: 'touristappid', envVersion: 'develop',
  topicId: 104, postNumber: 1, slug: 'number-theory', sort: 'activity',
  position: { id: 101, slug: 'number-theory', sort: 'activity', server: 'http://127.0.0.1:8999', fixture: false, pages: 1 },
};

test('return check only acts on an explicit approved synthetic demo', () => {
  assert.equal(parseArgs(['--check']), 8999);
  assert.equal(parseArgs(['--check', '--demo-port', '8998']), 8998);
  assert.throws(() => parseArgs([]));
  assert.throws(() => parseArgs(['--check', '--demo-port', '8000']));
  assert.doesNotThrow(() => assertReady(state, 8999, 'visible'));
  assert.throws(() => assertReady(state, 8999, 'hidden'), /前台/);
  assert.throws(() => assertReady({ ...state, keys: ['community.session'] }, 8999, 'visible'));
  assert.throws(() => assertReady({ ...state, appId: 'wx-real' }, 8999, 'visible'));
  assert.throws(() => assertReady({ ...state, position: null }, 8999, 'visible'));
  assert.throws(() => assertReady({ ...state, position: { ...state.position, fixture: true } }, 8999, 'visible'));
  assert.throws(() => assertReady({ ...state, sort: 'new' }, 8999, 'visible'));
  assert.throws(() => assertReady({ ...state, sort: 'other', position: { ...state.position, sort: 'other' } }, 8999, 'visible'));
  assert.throws(() => assertReady({ ...state, postNumber: 2 }, 8999, 'visible'));
  assert.throws(() => assertReady({ ...state, origin: 'http://127.0.0.1:8998' }, 8999, 'visible'));
  assert.throws(() => assertReady({ ...state, routes: ['pages/discussion/detail'] }, 8999, 'visible'));
});

test('a returned page must contain and display the same verified topic', () => {
  const page = { routes: ['pages/community/index', 'pages/community/detail'], state: 'ok',
    ids: [101, 102], position: null, slug: 'number-theory', sort: 'activity',
    origin: 'http://127.0.0.1:8999', fixture: false };
  assert.equal(returned(page, state.position, true), true);
  assert.equal(returned(page, state.position, false), false);
  assert.equal(returned({ ...page, ids: [102] }, state.position, true), false);
  assert.equal(returned({ ...page, state: 'error' }, state.position, true), false);
  assert.equal(returned({ ...page, sort: 'new' }, state.position, true), false);
  assert.equal(returned({ ...page, origin: 'http://127.0.0.1:8998' }, state.position, true), false);
  assert.equal(returned({ ...page, fixture: true }, state.position, true), false);
});
