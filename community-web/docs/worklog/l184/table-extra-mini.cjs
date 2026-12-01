const assert = require('node:assert/strict');
const path = require('node:path');
const { discussionView } = require(path.resolve(__dirname, '../../../../community-mobile/miniprogram/utils/read_model'));

(async () => {
  const response = await fetch('http://127.0.0.1:18975/api/v1/discussions/102');
  assert.equal(response.status, 200);
  const data = await response.json();
  const sourcePost = data.posts.filter(post => post.sourceMarkdown.includes('EXTRA-PUBLIC')).at(-1);
  assert.ok(sourcePost && !JSON.stringify(sourcePost).includes('EXTRA-PRIVATE'));
  const post = discussionView(data).posts.find(item => item.postNumber === sourcePost.postNumber);
  const text = post.contentBlocks.map(block => block.text).join('\n');
  assert.match(text, /EXTRA-PUBLIC/);
  assert.match(text, /a\|b/);
  assert.match(text, /\\\(x\+1\\\)/);
  assert.ok(!text.includes('EXTRA-PRIVATE'));
  console.log(JSON.stringify({postNumber: post.postNumber, extraReadable: true, formulaReadable: true, guestLocked: true}));
})().catch(error => { console.error(error); process.exitCode = 1; });
