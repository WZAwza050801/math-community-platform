async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18938', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    // Headless tabs do not reproduce foreground visibility consistently.
    await context.addInitScript(() => Object.defineProperty(document, 'hidden', {get: () => false}));
    const p = await context.newPage(), other = await context.newPage();
    const staffContext = await browser.newContext({viewport: {width, height: 844}});
    const staff = await staffContext.newPage();
    async function login(tab, email, next = '/account') {
      await tab.goto(base + '/login?next=' + encodeURIComponent(next));
      await tab.locator('form[action="/login"] [name=email]').fill(email);
      await tab.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await tab.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
      await tab.waitForURL(url => url.pathname === next);
    }
    async function blurFocus() {
      await p.evaluate(() => window.dispatchEvent(new Event('blur')));
      if (await p.locator('#post-3').isVisible()) throw new Error('old floor remained visible on blur');
      await p.evaluate(() => window.dispatchEvent(new Event('focus')));
    }
    await login(p, 'qiao.bei@outside.example', '/discussions/102/reply');
    await p.locator('textarea[name=sourceMarkdown]').fill('这是一条用于验证公开回复权限的回复。');
    await p.getByRole('button', {name: '发表回复'}).click();
    await p.waitForURL(/\/discussions\/102\?postNumber=\d+/);
    const replyNumber = Number(new URL(p.url()).searchParams.get('postNumber'));
    await p.goto(base + '/discussions/102');
    await p.locator('[data-discussion-guard]').waitFor();
    if (!(await p.locator('#post-3').innerText()).includes('GUARD-BROWSER-SECRET')) throw new Error('unlocked source missing');
    if (!(await p.locator('#post-200').innerText()).includes('GUARD-BROWSER-SECRET')) throw new Error('quote secret missing');
    if (await p.locator('#post-3 [data-discussion-projection] a[href*="attachments"]').count() < 1) throw new Error('attachment missing');
    const note = p.locator('#post-3 input[name=note]');
    await note.fill('未提交的举报说明');
    await p.evaluate(() => window.dispatchEvent(new Event('blur')));
    await login(other, 'wei.wei@campus.example');
    await p.evaluate(() => window.dispatchEvent(new Event('focus')));
    await p.getByText('当前账号已变化', {exact: false}).waitFor();
    if (await p.locator('#post-3').isVisible()) throw new Error('old account floor visible');
    const locked = await context.request.get(base + '/api/v1/discussions/102');
    const lockedData = await locked.json();
    if (JSON.stringify(lockedData).includes('GUARD-BROWSER-SECRET')) throw new Error('other account API exposed secret');
    if (lockedData.posts.find(post => post.postNumber === 3).attachments.length) throw new Error('other account received restricted attachments');
    if ((await context.request.get(base + '/api/v1/attachments/demo-pdf-1/content')).ok()) throw new Error('other account downloaded restricted attachment');
    await login(other, 'qiao.bei@outside.example');
    await p.getByRole('button', {name: '重试核对'}).click();
    await p.getByText('讨论内容或权限已变化', {exact: false}).waitFor();
    if (await note.inputValue() !== '未提交的举报说明') throw new Error('form content lost');
    if (await p.locator('#post-3 [data-discussion-projection]').isVisible()) throw new Error('old projection visible after account return');
    await p.reload();
    await p.locator('#post-3 [data-discussion-projection]').waitFor({state: 'visible'});
    await p.locator('#post-3 input[name=note]').fill('撤回后保留的说明');
    await login(staff, 's1@campus.example', '/discussions/102');
    const moderation = staff.locator('#post-' + replyNumber + ' form[action*="/actions"]');
    await staff.locator('#post-' + replyNumber + ' details').evaluate(el => { el.open = true; });
    await moderation.locator('[name=reason]').fill('隔离测试撤回公开回复');
    await moderation.getByRole('button', {name: '撤下此楼'}).click();
    await staff.waitForURL(/\/discussions\/102/);
    await blurFocus();
    await p.getByText('讨论内容或权限已变化', {exact: false}).waitFor();
    if (await p.locator('#post-3 [data-discussion-projection]').isVisible() || await p.locator('#post-200 [data-discussion-projection]').isVisible()) throw new Error('stale source or quote visible after withdrawal');
    if (await p.locator('#post-3 input[name=note]').inputValue() !== '撤回后保留的说明') throw new Error('withdrawal lost form');
    await p.screenshot({path: `docs/worklog/l184/discussion-guard-${browser.browserType().name()}-${width}.png`});
    results.push({width, replyNumber, accountSwitch: true, quoteAndAttachment: true, withdrawal: true, formPreserved: true});
    await context.close();
    await staffContext.close();
  }
  return results;
}
