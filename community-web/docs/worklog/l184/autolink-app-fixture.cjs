const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

(async () => {
  const response = await fetch('http://127.0.0.1:18963/api/v1/discussions/102');
  assert.equal(response.status, 200);
  const data = await response.json();
  const post = data.posts.filter(item => item.sourceMarkdown.includes('https://github.com/discourse/discourse') &&
    item.sourceMarkdown.includes('a'.repeat(100))).at(-1);
  assert.ok(post && !JSON.stringify(post).includes('/private-'));
  data.posts = [post];
  const target = path.join(os.tmpdir(), 'community-l184-autolink-flutter-v1', 'autolink-fixture.json');
  fs.writeFileSync(target, JSON.stringify(data), {flag: 'wx'});
  console.log(JSON.stringify({postNumber: post.postNumber, guestPrivate: true, fixture: 'isolated Flutter copy'}));
})().catch(error => { console.error(error); process.exitCode = 1; });
