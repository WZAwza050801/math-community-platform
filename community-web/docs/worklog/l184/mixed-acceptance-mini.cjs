const assert = require('node:assert/strict');
const {discussionView} = require('../../../../community-mobile/miniprogram/utils/read_model');
const base = 'http://127.0.0.1:18958';

(async () => {
  async function token(email) {
    const response = await fetch(base + '/api/v1/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({email, password: 'fixture-password'})});
    assert.equal(response.status, 200);
    return (await response.json()).token;
  }
  const author = await token('qiao.bei@outside.example'), reader = await token('wei.wei@campus.example');
  async function get(value) {
    const response = await fetch(base + '/api/v1/discussions/5001?postNumber=2',
      {headers: value ? {Authorization: 'Bearer ' + value} : {}});
    assert.equal(response.status, 200);
    return discussionView(await response.json()).posts.find(item => item.postNumber === 2);
  }
  const guest = await get(), own = await get(author), unlocked = await get(reader);
  for (const [name, post, visible] of [['guest', guest, false], ['author', own, true], ['unlocked', unlocked, true]]) {
    assert(post, name);
    const content = JSON.stringify(post.contentBlocks);
    assert(content.includes('中文推导') && content.includes('圆规猫挥手打招呼'), name);
    assert(post.contentBlocks.some(block => block.type === 'formula' && block.text === 'x^2+y^2=z^2' && block.nodes), name);
    assert(post.contentBlocks.some(block => block.type === 'text' && block.text.includes('a^2+b^2=c^2') && block.nodes), name);
    assert(content.includes('/discussions/102?postNumber=2#post-2'), name);
    assert(content.includes('https://www.bilibili.com/video/BV1bU4y1c7it?p=2'), name);
    assert.equal(content.includes('MIXED-PRIVATE-5001'), visible, name);
    assert.equal(content.includes('community-l184-mixed-acceptance-v1.pdf'), visible, name);
    assert.equal(content.includes('/api/v1/attachments/'), visible, name);
    assert.equal(post.attachments.length, visible ? 2 : 0, name);
  }
  console.log('mini-program model: mixed text, math, quote, emoji, Bili P2 and attachment visibility for guest, author and public reader');
})().catch(error => {console.error(error); process.exitCode = 1;});
