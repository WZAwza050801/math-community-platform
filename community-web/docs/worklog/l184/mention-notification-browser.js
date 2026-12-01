async page => {
  const base = 'http://127.0.0.1:18994', results = [];
  for (const width of [1100, 390]) {
    const contexts = await Promise.all(Array.from({length: 5}, () => page.context().browser().newContext({viewport: {width, height: 844}})));
    const [actor, recipient, topicAuthor, hiddenRecipient, staff] = await Promise.all(contexts.map(context => context.newPage()));
    async function login(p, email, next) {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      const form = p.locator('form[action="/login"]');
      await form.locator('[name=email]').fill(email);
      await form.locator('[name=password]').fill('fixture-password');
      await form.getByRole('button', {name: '登录'}).click();
    }
    await login(actor, 'qiao.bei@outside.example', '/discussions/102/reply');
    await login(recipient, 'r@campus.example', '/account/notifications?kind=mention&unread=1');
    await login(topicAuthor, 'lin.an@campus.example', '/account/notifications');
    await login(hiddenRecipient, 's2@campus.example', '/account/notifications');
    await login(staff, 's1@campus.example', '/staff/replies');
    const input = actor.locator('textarea[name=sourceMarkdown]');
    await actor.waitForFunction(() => document.querySelector('textarea[name=sourceMarkdown]')?.getAttribute('aria-autocomplete') === 'list');
    await input.fill('公开提及 @ruan');
    await actor.getByRole('option').filter({hasText: '@ruan-dang'}).waitFor({state: 'visible'});
    await input.press('Enter');
    await input.fill((await input.inputValue()) + ' @lin-an [replyview]@shen-er[/replyview]');
    await actor.getByRole('button', {name: '发表回复'}).click();
    const number = Number(new URL(actor.url()).searchParams.get('postNumber'));
    const recipientItems = (await (await recipient.request.get(base + '/api/v1/me/notifications?includeKind=true')).json()).items.filter(item => item.topicId === 102 && item.postNumber === number);
    const topicItems = (await (await topicAuthor.request.get(base + '/api/v1/me/notifications?includeKind=true')).json()).items.filter(item => item.topicId === 102 && item.postNumber === number);
    const hiddenItems = (await (await hiddenRecipient.request.get(base + '/api/v1/me/notifications?includeKind=true')).json()).items.filter(item => item.topicId === 102 && item.postNumber === number);
    if (recipientItems.length !== 1 || recipientItems[0].kind !== 'mention' || topicItems.length !== 1 || topicItems[0].kind !== 'reply' || hiddenItems.length) throw new Error('mention privacy or deduplication');
    await recipient.reload();
    const section = recipient.locator('section').filter({has: recipient.locator(`a[href="/discussions/102?postNumber=${number}#post-${number}"]`)});
    await section.waitFor({state: 'visible'});
    await section.getByRole('button', {name: '标为已读并打开'}).click();
    if (!recipient.url().endsWith(`postNumber=${number}#post-${number}`)) throw new Error('mention link');
    await actor.goto(base + '/discussions/105/reply');
    const pendingText = `待审提及 ${width}-${Date.now()} @ruan-dang`;
    await input.fill(pendingText);
    await actor.getByRole('button', {name: '发表回复'}).click();
    const own = actor.locator('section').filter({hasText: pendingText});
    const match = /第 (\d+) 楼/.exec(await own.textContent());
    if (!match) throw new Error('pending reply number');
    const pendingNumber = Number(match[1]);
    const before = (await (await recipient.request.get(base + '/api/v1/me/notifications?includeKind=true')).json()).items;
    if (before.some(item => item.topicId === 105 && item.postNumber === pendingNumber && item.kind === 'mention')) throw new Error('pending mention sent');
    await staff.reload();
    const review = staff.locator('section').filter({hasText: pendingText});
    await review.locator('textarea[name=reason]').fill('核对后公开');
    await review.getByRole('button', {name: '通过并公开'}).click();
    const after = (await (await recipient.request.get(base + '/api/v1/me/notifications?includeKind=true')).json()).items;
    if (after.filter(item => item.topicId === 105 && item.postNumber === pendingNumber && item.kind === 'mention').length !== 1) throw new Error('approved mention');
    results.push({width, autocomplete: true, publicMention: true, replyDedup: true, hiddenIgnored: true, pendingThenApproved: true, noticeNavigation: true});
    for (const context of contexts) await context.close();
  }
  return results;
}
