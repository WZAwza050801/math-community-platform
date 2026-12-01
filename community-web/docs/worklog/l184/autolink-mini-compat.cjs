const assert = require('node:assert/strict');
const path = require('node:path');
const { discussionView } = require(path.resolve(__dirname, '../../../../community-mobile/miniprogram/utils/read_model'));

(async () => {
  const response = await fetch('http://127.0.0.1:18963/api/v1/discussions/102');
  assert.equal(response.status, 200);
  const data = await response.json();
  const sourcePost = data.posts.filter(post => post.sourceMarkdown.includes('https://github.com/discourse/discourse') &&
    post.sourceMarkdown.includes('a'.repeat(100))).at(-1);
  assert.ok(sourcePost && !JSON.stringify(sourcePost).includes('/private-'));
  const post = discussionView(data).posts.find(item => item.postNumber === sourcePost.postNumber);
  const text = post.contentBlocks.map(block => block.text).join('\n');
  const links = post.contentBlocks.flatMap(block => block.links || []);
  const normal = 'https://github.com/discourse/discourse';
  assert.ok(text.includes(normal) && !text.includes('/private-'));
  assert.ok(links.some(link => link.href === normal && link.actionLabel === '复制链接：'));
  const copies = text.split(normal).length - 1;
  assert.equal(copies, 1, 'a bare URL must be displayed once');
  console.log(JSON.stringify({postNumber: post.postNumber, readable: true, copyAction: true, guestPrivate: true,
    visibleOccurrencesOfSameUrl: copies}));
})().catch(error => { console.error(error); process.exitCode = 1; });
