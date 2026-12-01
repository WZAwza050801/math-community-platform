const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');

test('reading tabs expose a search entry for their intended scope', () => {
  const app = JSON.parse(fs.readFileSync(path.join(root, 'app.json'), 'utf8'));
  assert.ok(app.pages.includes('pages/search/index'));
  const template = fs.readFileSync(path.join(root, 'templates/search-entry.wxml'), 'utf8');
  assert.match(template, /<navigator\b[^>]*url="\/pages\/search\/index\?scope=\{\{scope\}\}"/);
  assert.match(template, /\{\{label\}\}/);
  for (const [page, scope, label] of [
    ['news', 'all', '搜索问题、新闻和讨论'],
    ['community', 'discussion', '搜索讨论（可切换范围）'],
    ['problems', 'problem', '搜索问题（可切换范围）']
  ]) {
    const wxml = fs.readFileSync(path.join(root, `pages/${page}/index.wxml`), 'utf8');
    assert.match(wxml, /<import\b[^>]*src="\.\.\/\.\.\/templates\/search-entry\.wxml"/);
    assert.ok(wxml.includes(`data="{{scope: '${scope}', label: '${label}'}}"`));
  }
});
