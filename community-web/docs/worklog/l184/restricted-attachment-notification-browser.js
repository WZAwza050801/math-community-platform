async page => {
  const base = 'http://127.0.0.1:18957', browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), author = await context.newPage();
    async function login(p, email, next) {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      await p.locator('form[action="/login"] [name=email]').fill(email);
      await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    }
    await login(author, 'qiao.bei@outside.example', '/discussions/102/reply');
    await author.waitForURL('**/discussions/102/reply');
    await author.locator('textarea[name=sourceMarkdown]').fill('公开 @jiang-he 文件 @wei-wei.tex [replyview]隐藏正文[/replyview]');
    await author.locator('[data-file-input]').setInputFiles({name: '@wei-wei.tex', mimeType: 'text/plain', buffer: Buffer.from('proof')});
    await author.locator('[data-file-list] li').filter({hasText: '@wei-wei.tex'}).getByRole('button', {name: '插入正文'}).waitFor();
    const intent = await author.locator('input[name=intentId]').inputValue();
    await author.getByRole('button', {name: '发表回复'}).click();
    const receipt = await (await context.request.get(base + '/api/v1/me/submissions/reply/' + encodeURIComponent(intent))).json();
    if (!receipt.found || receipt.state !== 'published') throw new Error('missing public receipt');
    const guest = await browser.newContext({viewport: {width, height: 844}});
    const raw = await (await guest.request.get(base + `/api/v1/discussions/102?postNumber=${receipt.postNumber}`)).json();
    const post = raw.posts.find(item => item.postNumber === receipt.postNumber);
    if (!post || post.sourceMarkdown.includes('@wei-wei.tex') || post.attachments.length) throw new Error('restricted filename exposed');
    const recipientContext = await browser.newContext({viewport: {width, height: 844}}), recipient = await recipientContext.newPage();
    await login(recipient, 'wei.wei@campus.example', '/account/notifications');
    const inbox = await (await recipientContext.request.get(base + '/api/v1/me/notifications?includeKind=true')).json();
    if (inbox.items.some(item => item.topicId === 102 && item.postNumber === receipt.postNumber)) throw new Error('hidden filename generated notification');
    await recipient.goto(base + '/account/notifications');
    await recipient.screenshot({path: `docs/worklog/l184/restricted-attachment-notification-${browser.browserType().name()}-${width}.png`, fullPage: true});
    const publicContext = await browser.newContext({viewport: {width, height: 844}}), publicReader = await publicContext.newPage();
    await login(publicReader, 'e@campus.example', '/account/notifications');
    const publicInbox = await (await publicContext.request.get(base + '/api/v1/me/notifications?includeKind=true')).json();
    if (!publicInbox.items.some(item => item.topicId === 102 && item.postNumber === receipt.postNumber && item.kind === 'mention')) throw new Error('public mention missing');
    results.push({width, postNumber: receipt.postNumber, hiddenMention: 'no notification', publicMention: 'notified'});
    await Promise.all([context.close(), guest.close(), recipientContext.close(), publicContext.close()]);
  }
  return results;
}
