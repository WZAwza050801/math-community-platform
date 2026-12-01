async page => {
  const base = 'http://127.0.0.1:18994', results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}});
    const posterContext = await page.context().browser().newContext({viewport: {width, height: 844}});
    const p1 = await context.newPage(), p2 = await context.newPage(), poster = await posterContext.newPage();
    async function login(p, email, next) {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      const form = p.locator('form[action="/login"]');
      await form.locator('[name=email]').fill(email);
      await form.locator('[name=password]').fill('fixture-password');
      await form.getByRole('button', {name: '登录'}).click();
    }
    await login(p1, 'lin.an@campus.example', '/account/notifications?kind=reply&unread=1');
    await p2.goto(base + '/account/notifications?kind=reply&unread=1');
    const initial = (await (await p1.request.get(base + '/api/v1/me/notifications/unread-count')).json()).count;
    await p2.locator('[data-unread-badge]').waitFor({state: 'visible'});
    await login(poster, 'qiao.bei@outside.example', '/discussions/102/reply');
    await poster.locator('textarea[name=sourceMarkdown]').fill(`通知浏览器测试 ${width}-${Date.now()}`);
    await poster.getByRole('button', {name: '发表回复'}).click();
    const number = new URL(poster.url()).searchParams.get('postNumber');
    if (!number) throw new Error('reply not published');
    await p1.reload();
    await p2.evaluate(() => window.dispatchEvent(new Event('focus')));
    await p2.waitForFunction(expected => document.querySelector('[data-unread-badge]')?.textContent === `通知（${expected}）`, initial + 1);
    const section = p1.locator('section').filter({has: p1.locator(`a[href="/discussions/102?postNumber=${number}#post-${number}"]`)});
    await section.waitFor({state: 'visible'});
    await p1.screenshot({path: `docs/worklog/l184/notification-inbox-${width}.png`, fullPage: true});
    await section.getByRole('button', {name: '标为已读并打开'}).click();
    if (!p1.url().endsWith(`postNumber=${number}#post-${number}`)) throw new Error('notice navigation');
    await p2.waitForFunction(expected => document.querySelector('[data-unread-badge]')?.textContent === (expected ? `通知（${expected}）` : '通知'), initial);
    const final = (await (await p2.request.get(base + '/api/v1/me/notifications/unread-count')).json()).count;
    if (final !== initial) throw new Error('unread count');
    results.push({width, filter: true, readAndNavigate: true, crossTabRefresh: true, initialUnread: initial});
    await context.close();
    await posterContext.close();
  }
  return results;
}
