const assert = require('node:assert/strict');
const path = require('node:path');
const { discussionView } = require(path.resolve(__dirname, '../../../../community-mobile/miniprogram/utils/read_model'));
const base = 'http://127.0.0.1:18922';

(async () => {
  const response = await fetch(base + '/api/v1/discussions/102');
  assert.equal(response.status, 200);
  const data = await response.json();
  const sourcePost = data.posts.filter(post => post.sourceMarkdown.includes('LISTchromium1100')).at(-1);
  assert.ok(sourcePost);
  assert.ok(!JSON.stringify(sourcePost).includes('LIST-SECRET-LISTchromium1100'));
  const post = discussionView(data).posts.find(item => item.postNumber === sourcePost.postNumber);
  const text = post.contentBlocks.map(block => block.text).join('\n');
  assert.match(text, /- 中文 重点/);
  assert.match(text, /- 公式/);
  assert.ok(text.includes('\\(x+1\\)'));
  assert.ok(post.contentBlocks.some(block => Array.isArray(block.nodes) && block.text.includes('x+1')));
  assert.match(text, /3\. 第一项/);
  assert.ok(!text.includes('LIST-SECRET-LISTchromium1100'));
  console.log(JSON.stringify({postNumber: post.postNumber, legacyMarkers: true, formulaRetained: true, guestLocked: true}));
})().catch(error => { console.error(error); process.exitCode = 1; });
