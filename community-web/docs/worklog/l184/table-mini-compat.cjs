const assert = require('node:assert/strict');
const path = require('node:path');
const { discussionView } = require(path.resolve(__dirname, '../../../../community-mobile/miniprogram/utils/read_model'));
const base = 'http://127.0.0.1:18976';

(async () => {
  const response = await fetch(base + '/api/v1/discussions/102');
  assert.equal(response.status, 200);
  const data = await response.json();
  const sourcePost = data.posts.filter(post => post.sourceMarkdown.includes('列0LongHeaderABCDEFG')).at(-1);
  assert.ok(sourcePost);
  assert.ok(!JSON.stringify(sourcePost).includes('TABLE-BROWSER-SECRET'));
  const post = discussionView(data).posts.find(item => item.postNumber === sourcePost.postNumber);
  const text = post.contentBlocks.map(block => block.text).join('\n');
  assert.match(text, /列0LongHeaderABCDEFG/);
  assert.match(text, /中文\s*\|\s*\\\(x\+1\\\)\s*\|\s*a\|b/);
  assert.ok(post.contentBlocks.some(block => block.type === 'formula' && block.text === 'y^2'));
  assert.ok(!text.includes('TABLE-BROWSER-SECRET'));
  console.log(JSON.stringify({postNumber: post.postNumber, tableRowsReadable: true, formulaReadable: true, guestLocked: true}));
})().catch(error => { console.error(error); process.exitCode = 1; });
