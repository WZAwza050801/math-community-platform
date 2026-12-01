async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18937', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    await context.addInitScript(() => Object.defineProperty(document, 'hidden', {get: () => false}));
    const p = await context.newPage();
    const otherContext = await browser.newContext({viewport: {width, height: 844}});
    const other = await otherContext.newPage();
    const staffContext = await browser.newContext({viewport: {width, height: 844}});
    const staff = await staffContext.newPage();
    async function login(tab, email, next) {
      await tab.goto(base + '/login?next=' + encodeURIComponent(next));
      await tab.locator('form[action="/login"] [name=email]').fill(email);
      await tab.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await tab.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
      await tab.waitForURL(url => url.pathname === next);
    }
    await login(p, 'qiao.bei@outside.example', '/discussions/102/reply');
    await p.locator('textarea[name=sourceMarkdown]').fill('我已阅读这道数学问题并留下公开回复。');
    await p.getByRole('button', {name: '发表回复'}).click();
    await p.waitForURL(/\/discussions\/102\?postNumber=\d+/);
    const number = Number(new URL(p.url()).searchParams.get('postNumber'));
    await p.goto(base + '/discussions/102?window=1&postNumber=50');
    if (!(await p.locator('#post-50').innerText()).includes('RESTRICTED-50')) throw new Error('public reply did not unlock content');
    await login(other, 'wei.wei@campus.example', '/discussions/102');
    await other.goto(base + '/discussions/102?window=1&postNumber=50');
    if ((await other.locator('#post-50').innerText()).includes('RESTRICTED-50')) throw new Error('unreplied reader saw content');
    const guest = await browser.newContext({viewport: {width, height: 844}});
    const guestPayload = await (await guest.request.get(base + '/api/v1/discussions/102/post-window?postNumber=50&limit=50')).text();
    if (guestPayload.includes('RESTRICTED-50')) throw new Error('guest API exposed restricted content');
    await guest.close();
    await login(staff, 's1@campus.example', '/discussions/102');
    await staff.goto(base + '/discussions/102?postNumber=' + number);
    const floor = staff.locator('#post-' + number);
    await floor.locator('details').evaluate(el => { el.open = true; });
    const form = floor.locator('form[action*="/actions"]');
    await form.locator('[name=reason]').fill('隔离测试撤下唯一公开回复');
    await form.getByRole('button', {name: '撤下此楼'}).click();
    await staff.waitForURL(/\/discussions\/102/);
    await p.evaluate(() => { window.dispatchEvent(new Event('blur')); window.dispatchEvent(new Event('focus')); });
    await p.getByText('讨论内容或权限已变化', {exact: false}).waitFor();
    if (await p.locator('#post-50 [data-discussion-projection]').isVisible()) throw new Error('old projection visible');
    await p.reload();
    if ((await p.locator('#post-50').innerText()).includes('RESTRICTED-50')) throw new Error('withdrawal did not relock');
    await p.screenshot({path: `docs/worklog/l184/visibility-cache-${browser.browserType().name()}-${width}.png`});
    results.push({width, reply: number, publicUnlock: true, guestAndOtherLocked: true, withdrawalRelock: true});
    await context.close(); await otherContext.close(); await staffContext.close();
  }
  return results;
}
