// Run only against make-mobile-compat.py's isolated fixture and local server.
const assert = require('node:assert/strict');
const path = require('node:path');
const { discussionView } = require(path.resolve(__dirname, '../../../../community-mobile/miniprogram/utils/read_model'));
const base = 'http://127.0.0.1:18981';

async function json(url, options = {}) {
  const response = await fetch(base + url, options);
  const body = await response.json();
  assert.equal(response.status, 200, JSON.stringify(body));
  return body;
}
async function login(email) {
  const data = await json('/api/v1/auth/login', {method: 'POST', headers: {'content-type': 'application/json'},
    body: JSON.stringify({email, password: 'fixture-password'})});
  return {authorization: 'Bearer ' + data.token};
}
async function read(headers = {}) {
  const data = await json('/api/v1/discussions/102?postNumber=50', {headers});
  const apiPost = data.posts.find(post => post.postNumber === 50);
  const view = discussionView(data);
  const miniPost = view.posts.find(post => post.postNumber === 50);
  return {apiPost, miniPost};
}
async function main() {
  if (process.argv[2] === '--attachments') {
    const fs = require('node:fs');
    const fixture = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
    const post = discussionView(fixture.discussion).posts[0];
    assert.equal(fixture.discussion.posts[0].attachments.length, 3);
    assert.deepEqual(post.attachments.map(item => item.name).sort(), ['large.pdf', 'proof.tex', 'small.png']);
    console.log(JSON.stringify({apiFiles: 3, visibleToCurrentMiniProgram: ['small.png', 'large.pdf', 'proof.tex']}));
    return;
  }
  const author = await login('lin.an@campus.example');
  const pending = await login('wei.wei@campus.example');
  const guest = await read(), waiting = await read(pending), owned = await read(author);
  for (const locked of [guest, waiting]) {
    assert.ok(!JSON.stringify(locked).includes('MOBILE-SECRET'));
    const blocks = locked.miniPost.contentBlocks;
    const text = blocks.map(block => block.text).join(' ');
    assert.match(text, /中文/);
    assert.match(text, /圆规猫挥手打招呼/);
    assert.match(text, /\$100/);
    assert.ok(blocks.some(block => block.type === 'formula' && block.text === '\\frac{1}{2}' && block.nodes));
    assert.match(text, /\$10/);
    const links = blocks.flatMap(block => block.links || []);
    assert.ok(links.some(link => link.href === 'https://github.com/example/repo'));
    assert.ok(links.some(link => link.href === 'https://example.test/graph.png'));
    assert.ok(links.some(link => link.href === 'https://www.bilibili.com/video/BV1GJ411x7h7?p=2'));
  }
  assert.match(JSON.stringify(owned), /MOBILE-SECRET/);
  const reply = await json('/api/v1/discussions/102/replies', {method: 'POST',
    headers: {...pending, 'content-type': 'application/json'},
    body: JSON.stringify({sourceMarkdown: '公开回复后解锁兼容测试', intentId: 'mobile-compat-fixture-public-1'})});
  assert.equal(reply.state, 'published');
  const unlocked = await read(pending);
  assert.match(JSON.stringify(unlocked), /MOBILE-SECRET/);
  console.log(JSON.stringify({guestLocked: true, pendingLocked: true, authorVisible: true,
    publicReplyUnlocked: true, chinese: true, formula: true, codeAndMoney: true, emojiText: true,
    github: true, imageLink: true, biliPart2Link: true}));
}
main().catch(error => { console.error(error); process.exitCode = 1; });
