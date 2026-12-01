async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18972', results = [];
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const a = await context.newPage(), b = await context.newPage();
    async function login(p, email, next) {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      await p.locator('[name=email]').fill(email);
      await p.locator('[name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button').click();
    }
    await login(a, 'lin.an@campus.example', '/account/bookmarks');
    const group = `私人-${browser.browserType().name()}-${width}-${Date.now()}`;
    const create = a.locator('form[action="/account/bookmarks/groups"]').first();
    await create.locator('[name=name]').fill(group);
    await create.getByRole('button', {name: '创建分组'}).click();
    await a.getByRole('heading', {name: group}).waitFor();
    await a.locator('form[action="/account/bookmarks/groups"] [name=name]').first().fill('尚未提交的组名');
    await a.route('**/api/v1/me/notifications/summary', route => route.abort());
    await a.evaluate(() => window.dispatchEvent(new Event('focus')));
    await a.getByText('暂时无法核对账号，收藏已隐藏。').waitFor();
    assert(await a.getByRole('heading', {name: group}).isHidden(), 'network failure left private content visible');
    await a.unroute('**/api/v1/me/notifications/summary');
    const retry = a.getByRole('button', {name: '重试核对账号'});
    await retry.focus();
    await a.keyboard.press('Enter');
    await a.getByRole('heading', {name: group}).waitFor();
    assert(await a.locator('form[action="/account/bookmarks/groups"] [name=name]').first().inputValue() === '尚未提交的组名', 'retry lost unsent name');
    assert(await a.evaluate(() => document.activeElement === document.querySelector('[data-private-owner] h1')), 'retry focus lost');
    await b.goto(base + '/account');
    let checked = 0;
    await a.route('**/api/v1/me/notifications/summary', async route => {
      checked++;
      if (checked <= 2) {
        await new Promise(resolve => setTimeout(resolve, 1200));
        await route.fulfill({json: {handle: 'lin-an', count: 0}}).catch(() => {});
      } else await route.fulfill({status: 401}).catch(() => {});
    });
    await a.evaluate(() => window.dispatchEvent(new Event('focus')));
    await a.waitForTimeout(150);
    await b.getByRole('button', {name: '退出这一台设备'}).click();
    await login(b, 'qiao.bei@outside.example', '/account');
    await a.bringToFront();
    await a.waitForTimeout(1500);
    const oldPrivateVisible = await a.getByRole('heading', {name: group}).isVisible();
    await a.screenshot({path: `docs/worklog/l184/bookmark-switch-${browser.browserType().name()}-${width}.png`});
    assert(await a.locator('header .account').isHidden(), 'old identity still visible after switch');
    assert(checked >= 3, 'did not exercise out-of-order account checks');
    await a.unroute('**/api/v1/me/notifications/summary');
    await a.getByRole('link', {name: '重新打开收藏'}).click();
    assert(await a.getByRole('heading', {name: group}).count() === 0, 'old group visible to new account');
    results.push({width, oldPrivateVisible, recovery: true, unsentPreserved: true, url: a.url()});
    assert(!oldPrivateVisible, 'previous account bookmark group remains visible after account switch');
    await login(a, 'lin.an@campus.example', '/account/bookmarks');
    const ownGroup = a.locator('section').filter({has: a.getByRole('heading', {name: group})});
    await ownGroup.getByRole('button', {name: '删除分组'}).click();
    assert(await a.getByRole('heading', {name: group}).count() === 0, 'fixture group cleanup');
    await context.close();
  }
  const plainContext = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const plain = await plainContext.newPage();
  await plain.goto(base + '/login?next=%2Faccount%2Fbookmarks');
  await plain.locator('[name=email]').fill('lin.an@campus.example');
  await plain.locator('[name=password]').fill('fixture-password');
  await plain.locator('form[action="/login"] button').click();
  assert(await plain.getByRole('heading', {name: '我的收藏'}).isVisible(), 'no-script bookmarks unavailable');
  assert(await plain.locator('[data-private-session-status]').isHidden(), 'no-script session status visible');
  results.push({width: 390, javascript: false, bookmarks: true});
  await plainContext.close();
  return results;
}
