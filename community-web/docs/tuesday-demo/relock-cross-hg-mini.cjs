const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '../../..');
const fixtures = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const { discussionView } = require(path.join(root, 'community-mobile/miniprogram/utils/read_model'));
const results = {};
for (const stage of ['unreplied', 'pending', 'approved', 'withdrawn', 'restored']) {
  const visible = stage === 'approved' || stage === 'restored';
  const post = discussionView(fixtures[stage]).posts.find(item => item.postNumber === 1);
  assert(post);
  const body = JSON.stringify(post.contentBlocks);
  assert(body.includes('中文') && body.includes('$100') && body.includes('圆规猫挥手打招呼'));
  assert(post.contentBlocks.some(block => block.type === 'formula' && block.text === '\\frac{1}{2}' && block.nodes));
  assert(body.includes('/discussions/102?postNumber=3#post-3'));
  assert.equal(body.includes('HG-SECRET-MARKER'), visible);
  assert.deepEqual(post.attachments.map(item => item.name).sort(), visible ? ['large.pdf', 'proof.tex', 'small.png'] : []);
  results[stage] = {secret_visible: visible, attachments: post.attachments.map(item => item.name).sort()};
}
console.log(JSON.stringify(results, null, 2));
