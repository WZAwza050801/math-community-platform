async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18972', results = [];
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const cases = [
    {path: '/account/following?scope=community', label: '关注动态', selector: '[data-list-content] .title-link'},
    {path: '/account/notifications?kind=system&unread=0', label: '通知', selector: 'text=PRIVATE-USER-A-NOTICE'},
  ];
  for (const width of [1100, 390]) for (const item of cases) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const a = await context.newPage(), b = await context.newPage();
    const login = async (p, email, next) => {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      await p.locator('[name=email]').fill(email);
      await p.locator('[name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button').click();
    };
    await login(a, 'lin.an@campus.example', item.path);
    const target = a.locator(item.selector).first();
    await target.waitFor();
    const originalUrl = a.url();
    await a.route('**/api/v1/me/notifications/summary', route => route.abort());
    await a.evaluate(() => window.dispatchEvent(new Event('focus')));
    await a.getByText(`暂时无法核对账号，${item.label}已隐藏。`).waitFor();
    assert(await target.isHidden(), 'private content visible when check fails');
    await a.unroute('**/api/v1/me/notifications/summary');
    const retry = a.getByRole('button', {name: '重试核对账号'});
    await retry.focus();
    await a.keyboard.press('Enter');
    await target.waitFor();
    assert(a.url() === originalUrl, 'filter lost on retry');
    assert(await a.evaluate(() => document.activeElement === document.querySelector('[data-private-owner] h1')), 'keyboard focus lost');
    await b.goto(base + '/account');
    await login(b, 'qiao.bei@outside.example', '/account');
    await a.bringToFront();
    await a.getByRole('link', {name: `重新打开${item.label}`}).waitFor();
    assert((await a.locator('[data-private-session-message]').innerText()).includes('账号已变化'), 'direct account switch not detected');
    assert(await target.isHidden(), 'previous account private content visible');
    assert(await a.locator('header .account').isHidden(), 'previous account identity visible');
    await a.locator('[data-private-session-status]').screenshot({path: `docs/worklog/l184/private-list-switch-${item.label === '通知' ? 'notifications' : 'following'}-${browser.browserType().name()}-${width}.png`});
    await a.getByRole('link', {name: `重新打开${item.label}`}).click();
    if (item.label === '通知') assert(await a.getByText('PRIVATE-USER-A-NOTICE').count() === 0, 'other account notification');
    results.push({width, path: item.path, retry: true, filter: true, switched: true});
    await context.close();
  }
  const noScript = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const p = await noScript.newPage();
  await p.goto(base + '/login?next=%2Faccount%2Fnotifications');
  await p.locator('[name=email]').fill('lin.an@campus.example');
  await p.locator('[name=password]').fill('fixture-password');
  await p.locator('form[action="/login"] button').click();
  await p.getByText('PRIVATE-USER-A-NOTICE').waitFor();
  await p.goto(base + '/account/following');
  await p.locator('[data-list-content] .title-link').first().waitFor();
  results.push({width: 390, javascript: false, normalNavigation: true});
  await noScript.close();
  return results;
}
