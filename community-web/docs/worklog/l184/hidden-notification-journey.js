async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18969', results = [];
  for (const width of [1100, 390]) {
    const contexts = await Promise.all(Array.from({length: 4}, () => browser.newContext({viewport: {width, height: 844}})));
    const [actor, reader, recipient, staff] = await Promise.all(contexts.map(context => context.newPage()));
    async function login(p, email, next) {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      const form = p.locator('form[action="/login"]');
      await form.locator('[name=email]').fill(email);
      await form.locator('[name=password]').fill('fixture-password');
      await form.getByRole('button', {name: '登录'}).click();
      await p.waitForLoadState('load');
    }
    await login(actor, 'qiao.bei@outside.example', '/discussions/105/reply');
    await login(reader, 'wei.wei@campus.example', '/discussions/105');
    await login(recipient, 'e@campus.example', '/account/notifications?kind=mention');
    await login(staff, 's1@campus.example', '/staff/replies');
    const nonce = `${browser.browserType().name()}-${width}-${Date.now()}`;
    const secret = `PRIVATE-${nonce}`, label = `受限通知回执-${nonce}`;
    await actor.locator('textarea[name=sourceMarkdown]').fill(`${label} @jiang-he [replyview]${secret} @wei-wei[/replyview]`);
    await actor.getByRole('button', {name: '发表回复'}).click();
    const section = actor.locator('section').filter({hasText: label});
    const match = /第 (\d+) 楼/.exec(await section.textContent());
    if (!match) throw new Error('pending floor missing');
    const postNumber = Number(match[1]);
    async function notices(p) { return (await (await p.request.get(base + '/api/v1/me/notifications?includeKind=true')).json()).items
      .filter(item => item.topicId === 105 && item.postNumber === postNumber); }
    if ((await reader.content()).includes(secret) || (await notices(recipient)).length) throw new Error('pending content or notice leaked');
    await staff.reload();
    const review = staff.locator('section').filter({hasText: label});
    await review.locator('textarea[name=reason]').fill('核对后公开');
    await review.getByRole('button', {name: '通过并公开'}).click();
    await reader.reload();
    if ((await reader.content()).includes(secret) || (await notices(reader)).some(item => item.kind === 'mention') ||
        (await notices(recipient)).filter(item => item.kind === 'mention').length !== 1) throw new Error('published restriction or notice wrong');

    await reader.goto(base + '/discussions/105/reply');
    const replyText = `申请解锁-${nonce}`;
    await reader.locator('textarea[name=sourceMarkdown]').fill(replyText);
    await reader.getByRole('button', {name: '发表回复'}).click();
    const replySection = reader.locator('section').filter({hasText: replyText});
    const replyMatch = /第 (\d+) 楼/.exec(await replySection.textContent());
    if (!replyMatch) throw new Error('pending unlock reply missing');
    const replyNumber = Number(replyMatch[1]);
    if ((await (await reader.request.get(base + '/api/v1/discussions/105')).text()).includes(secret)) throw new Error('pending unlocked content');
    await staff.goto(base + '/staff/replies');
    const unlockReview = staff.locator('section').filter({hasText: replyText});
    await unlockReview.locator('textarea[name=reason]').fill('核对公开');
    await unlockReview.getByRole('button', {name: '通过并公开'}).click();
    await reader.goto(base + `/discussions/105?postNumber=${postNumber}`);
    if (!(await reader.content()).includes(secret)) throw new Error('approved reply did not unlock');
    await staff.goto(base + `/discussions/105?postNumber=${replyNumber}`);
    const floor = staff.locator(`#post-${replyNumber}`);
    await floor.locator('details').filter({hasText: '站务处理此楼'}).locator('summary').click();
    await floor.locator('textarea[name=reason]').fill('撤回公开回复');
    await floor.getByRole('button', {name: '撤下此楼'}).click();
    await reader.reload();
    if ((await reader.content()).includes(secret)) throw new Error('withdrawal did not relock');

    await actor.goto(base + `/discussions/105/posts/${postNumber}/correct`);
    await actor.locator('textarea[name=sourceMarkdown]').fill(`${label} [replyview]${secret} @wei-wei @jiang-he[/replyview]`);
    await actor.locator('textarea[name=reason]').fill('调整可见范围');
    await actor.getByRole('button', {name: '提交更正'}).click();
    if ((await notices(recipient)).filter(item => item.kind === 'mention').length !== 1) throw new Error('pending correction hid previous public mention');
    await staff.goto(base + '/staff/corrections');
    const correction = staff.locator('section').filter({hasText: label});
    await correction.locator('textarea[name=reason]').fill('更正已核对');
    await correction.getByRole('button', {name: '通过更正'}).click();
    if ((await notices(recipient)).some(item => item.kind === 'mention') || (await notices(reader)).some(item => item.kind === 'mention')) throw new Error('hidden mention notice visible');
    await recipient.reload();
    if ((await recipient.content()).includes(secret)) throw new Error('secret leaked into notice UI');
    await recipient.screenshot({path: `docs/worklog/l184/hidden-notice-${browser.browserType().name()}-${width}.png`, fullPage: true});
    results.push({width, pendingPrivate: true, approvedNoticeFiltered: true, pendingCannotUnlock: true,
      approvedUnlock: true, withdrawnRelock: true, correctionReview: true});
    for (const context of contexts) await context.close();
  }
  return results;
}
