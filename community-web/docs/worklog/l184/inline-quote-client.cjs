const assert = require('node:assert/strict');
const {discussionView} = require('../../../../community-mobile/miniprogram/utils/read_model');

(async () => {
  const response = await fetch('http://127.0.0.1:18962/api/v1/discussions/102?postNumber=12');
  assert.equal(response.status, 200);
  const payload = await response.json();
  const view = discussionView(payload);
  const post = view.posts.find(item => item.postNumber === 12);
  assert(post);
  const content = JSON.stringify(post.contentBlocks);
  assert(content.includes('第 2 楼'));
  assert(content.includes('/discussions/102?postNumber=2#post-2'));
  assert(post.contentBlocks.some(block => Array.isArray(block.links) && block.links.some(
    link => link.href === '/discussions/102?postNumber=2#post-2' && link.actionLabel === '打开：')));
  assert(!content.includes('BROWSER-SECRET-QUOTE'));
  console.log('mini-program read model: quote text and floor open action; restricted excerpt absent');
})().catch(error => {console.error(error); process.exitCode = 1;});
