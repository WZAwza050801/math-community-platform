const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '../../..');
const fixtures = JSON.parse(fs.readFileSync(path.join(root, '_scratch/l184-v6-cross-client-v1/fixtures.json'), 'utf8'));
const {discussionView} = require(path.join(root, 'community-mobile/miniprogram/utils/read_model'));
const result = {};
for (const role of ['guest', 'pending', 'author', 'unlocked']) {
  const post = discussionView(fixtures[role]).posts.find(item => item.postNumber === 50);
  assert(post);
  const visible = role === 'author' || role === 'unlocked';
  const body = JSON.stringify(post.contentBlocks);
  assert(body.includes('中文') && body.includes('圆规猫挥手打招呼') && body.includes('$100'));
  assert(body.includes('中文列表第一项') && body.includes('数学列表第二项'));
  assert(post.contentBlocks.some(block => block.type === 'formula' && block.text === '\\frac{1}{2}' && block.nodes));
  assert(body.includes('https://github.com/example/repo') && body.includes('BV1GJ411x7h7?p=2'));
  assert(body.includes('/discussions/102?postNumber=3#post-3'));
  assert.equal(body.includes('MOBILE-SECRET'), visible);
  assert.deepEqual(post.attachments.map(a => a.name).sort(), visible ? ['large.pdf','proof.tex','small.png'] : []);
  result[role] = {hidden: !visible, attachment_names: post.attachments.map(a => a.name).sort(),
                  math: true, original_floor_link: true, emoji_alt: true};
}
console.log(JSON.stringify(result));
