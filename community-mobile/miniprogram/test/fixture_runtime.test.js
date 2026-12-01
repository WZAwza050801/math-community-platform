const test = require('node:test');
const assert = require('node:assert/strict');
const Module = require('node:module');
const expected = require('../fixtures/demo.json');

test('mini-program fixture loads without requiring JSON and matches the shared data', () => {
  const originalLoad = Module._load;
  Module._load = function (request, parent, isMain) {
    if (request.endsWith('.json')) throw new Error('WeChat cannot require JSON as a module');
    return originalLoad.call(this, request, parent, isMain);
  };
  try {
    delete require.cache[require.resolve('../utils/logic')];
    assert.deepEqual(require('../utils/logic').demo, expected);
  } finally {
    Module._load = originalLoad;
  }
});
