async page => {
  const results = [];
  const base = 'http://127.0.0.1:18995';
  for (const width of [1100, 390]) {
    const contexts = await Promise.all(Array.from({length: 5}, () => page.context().browser().newContext({viewport: {width, height: 844}})));
    const [guest, unread, pending, author, staff] = await Promise.all(contexts.map(context => context.newPage()));
    async function login(p, email, next) {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      const form = p.locator('form[action="/login"]');
      await form.locator('[name=email]').fill(email);
      await form.locator('[name=password]').fill('fixture-password');
      await form.getByRole('button', {name: '登录'}).click();
    }
    await login(unread, 'wei.wei@campus.example', '/discussions/102?postNumber=3');
    await login(pending, 'qiao.bei@outside.example', '/discussions/102?postNumber=3');
    await login(author, 'lin.an@campus.example', '/discussions/102/reply?postNumber=3');
    await login(staff, 's1@campus.example', '/discussions/102?postNumber=3');
    await author.locator('textarea[name=excerpt]').fill('visibility-l184-secret');
    await author.locator('textarea[name=sourceMarkdown]').fill('系统引用权限验证 ' + width);
    await author.getByRole('button', {name: '发表引用'}).click();
    const quoteNumber = new URL(author.url()).searchParams.get('postNumber');
    if (!quoteNumber) throw new Error('quoted reply location');
    async function check(p, allowed) {
      const response = await p.request.get(base + '/api/v1/discussions/102?postNumber=3');
      const text = await response.text();
      if (text.includes('visibility-l184-secret') !== allowed) throw new Error('API visibility');
      if (!response.headers()['cache-control'].includes('no-store')) throw new Error('API cache');
      const attachment = await p.request.get(base + '/api/v1/attachments/demo-image-1/content');
      if (attachment.status() !== (allowed ? 200 : 404)) throw new Error('attachment visibility');
      await p.goto(base + '/discussions/102?postNumber=3');
      if ((await p.locator('#post-3').textContent()).includes('visibility-l184-secret') !== allowed) throw new Error('HTML visibility');
      const reply = await p.request.get(base + '/discussions/102/reply?postNumber=3');
      if (!allowed && (await reply.text()).includes('visibility-l184-secret')) throw new Error('quote form visibility');
      const quoted = await (await p.request.get(base + '/api/v1/discussions/102?postNumber=' + quoteNumber)).json();
      const quotedFloor = quoted.posts.find(post => String(post.postNumber) === quoteNumber);
      if (!quotedFloor || String(quotedFloor.quoteRef.excerpt || '').includes('visibility-l184-secret') !== allowed) throw new Error('system quote visibility');
    }
    for (const p of [guest, unread, pending]) await check(p, false);
    for (const p of [author, staff]) await check(p, true);
    await pending.goto(base + '/discussions/102/reply');
    await pending.locator('textarea[name=sourceMarkdown]').fill('公开回复后解锁 ' + width);
    await pending.getByRole('button', {name: '发表回复'}).click();
    const match = /postNumber=(\d+)/.exec(pending.url());
    if (!match) throw new Error('public reply location');
    const number = match[1];
    await check(pending, true);
    await staff.goto(base + '/discussions/102?postNumber=' + number);
    const floor = staff.locator('#post-' + number);
    await floor.getByText('站务处理此楼').click();
    await floor.locator('textarea[name=reason]').fill('权限回归：撤下公开回复');
    await floor.getByRole('button', {name: '撤下此楼'}).click();
    await check(pending, false);
    results.push({width, guest: true, noReply: true, pendingReply: true, author: true, staff: true, publishedReply: true, revokedAfterWithdrawal: true, htmlApiQuoteAttachment: true});
    for (const context of contexts) await context.close();
  }
  return results;
}
