const assert = require('node:assert/strict');
const {discussionView} = require('../../../../community-mobile/miniprogram/utils/read_model');

(async () => {
  const response = await fetch('http://127.0.0.1:18959/api/v1/discussions/102?postNumber=24');
  assert.equal(response.status, 200);
  const payload = await response.json(), view = discussionView(payload);
  const post = view.posts.find(item => item.postNumber === 24);
  assert(post);
  const content = JSON.stringify(post.contentBlocks);
  assert(content.includes('https://example.org/path/:emoji[compass-cat-wave]:'));
  assert(content.includes('圆规猫挥手打招呼'));
  assert(!content.includes('EMOJI-URL-SECRET'));
  assert(post.contentBlocks.some(block => Array.isArray(block.links) && block.links.some(
    link => link.href.includes('%5Bcompass-cat-wave%5D') && link.actionLabel === '复制链接：')));
  console.log('mini-program model: full URL with copy action, emoji alternative text, restricted text absent');
})().catch(error => {console.error(error); process.exitCode = 1;});
