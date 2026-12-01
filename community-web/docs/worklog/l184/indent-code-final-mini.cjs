const assert = require('node:assert/strict');
const {discussionView} = require('../../../../community-mobile/miniprogram/utils/read_model');
const base = 'http://127.0.0.1:18940', number = 12, secret = 'INDENT-SECRET-1100-reply';

(async () => {
  async function login(email) {
    const response = await fetch(base + '/api/v1/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({email, password: 'fixture-password'})});
    assert.equal(response.status, 200);
    return (await response.json()).token;
  }
  const author = await login('qiao.bei@outside.example');
  const reader = await login('wei.wei@campus.example');
  const staff = await login('s1@campus.example');
  async function model(token, canSee) {
    const response = await fetch(base + '/api/v1/discussions/102?postNumber=' + number,
      {headers: token ? {Authorization: 'Bearer ' + token} : {}});
    assert.equal(response.status, 200);
    const item = discussionView(await response.json()).posts.find(post => post.postNumber === number);
    assert(item);
    const codes = item.contentBlocks.filter(block => block.type === 'code');
    assert(codes.some(block => block.text.includes('$$INDENT-CODE-chromium-1100-reply$$') && block.text.includes('\\(literal\\)')));
    assert.equal(JSON.stringify(item.contentBlocks).includes(secret), canSee);
    assert.equal(codes.some(block => block.text.includes(secret)), canSee);
  }
  await model(null, false);
  await model(reader, false);
  await model(author, true);
  await model(staff, true);
  const quote = await fetch(base + '/discussions/102/reply?postNumber=' + number, {headers: {Authorization: 'Bearer ' + reader}});
  assert.equal(quote.status, 200);
  assert(!(await quote.text()).includes(secret));
  const pending = await fetch(base + '/api/v1/discussions/102/replies', {method: 'POST',
    headers: {Authorization: 'Bearer ' + reader, 'Content-Type': 'application/json'},
    body: JSON.stringify({sourceMarkdown: 'Pending reply', intentId: 'indent-mini-pending-01'})});
  assert.equal(pending.status, 200);
  const reply = await pending.json();
  assert.equal(reply.state, 'pending');
  await model(reader, false);
  const approval = await fetch(`${base}/api/v1/staff/discussions/102/posts/${reply.postNumber}/approve`, {method: 'POST',
    headers: {Authorization: 'Bearer ' + staff, 'Content-Type': 'application/json'},
    body: JSON.stringify({expectedPostVersion: reply.version, reason: 'Check', intentId: 'indent-mini-approval-01'})});
  assert.equal(approval.status, 200);
  await model(reader, true);
  console.log('mini-program model: code literal, guest, non-replier, pending, author, staff and public replier verified');
})().catch(error => {console.error(error); process.exitCode = 1;});
