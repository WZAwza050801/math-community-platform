async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18972', results = [];
  const assert = (value, message) => { if (!value) throw new Error(message); };
  const cases = [
    {path: '/account/reports', label: '我的举报', selector: 'text=rp-private-fixture'},
    {path: '/account/reports/rp-private-fixture', label: '我的举报', selector: 'text=rp-private-fixture'},
    {path: '/account/moderation-actions', label: '我的处理记录', selector: 'text=PRIVATE-MODERATION-REASON'},
  ];
  for (const width of [1100, 390]) for (const item of cases) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const a = await context.newPage(), b = await context.newPage();
    async function login(p, email, next) {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      await p.locator('[name=email]').fill(email);
      await p.locator('[name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button').click();
    }
    await login(a, 'lin.an@campus.example', item.path);
    const privateItem = a.locator(item.selector).first();
    await privateItem.waitFor();
    await a.route('**/api/v1/me/notifications/summary', route => route.abort());
    await a.evaluate(() => window.dispatchEvent(new Event('focus')));
    await a.getByText(`暂时无法核对账号，${item.label}已隐藏。`).waitFor();
    assert(await privateItem.isHidden(), 'private record visible during failed verification');
    await a.unroute('**/api/v1/me/notifications/summary');
    await a.getByRole('button', {name: '重试核对账号'}).click();
    await privateItem.waitFor();
    assert(await a.evaluate(() => document.activeElement === document.querySelector('[data-private-owner] h1')), 'retry focus lost');
    await login(b, 'qiao.bei@outside.example', '/account');
    assert((await b.request.get(base + '/account/reports/rp-private-fixture')).status() === 404, 'other account read report receipt');
    const privateActions = await b.request.get(base + '/api/v1/me/moderation-actions');
    assert(privateActions.ok() && !(await privateActions.text()).includes('PRIVATE-MODERATION-REASON'), 'other account read private reason');
    await a.bringToFront();
    await a.waitForTimeout(1000);
    assert(await privateItem.isHidden(), `old account private record still visible: ${item.path}`);
    assert(await a.locator('header .account').isHidden(), 'old identity visible');
    const open = a.getByRole('link', {name: `重新打开${item.label}`});
    await open.waitFor();
    await a.locator('[data-private-session-status]').screenshot({path: `docs/worklog/l184/private-records-${browser.browserType().name()}-${width}-${item.path.split('/').pop()}.png`});
    await open.focus();
    await Promise.all([a.waitForNavigation(), a.keyboard.press('Enter')]);
    assert(await a.locator(item.selector).count() === 0, 'record visible to second account');
    results.push({width, path: item.path, hidden: true, reopen: true});
    await context.close();
  }
  const noScript = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const p = await noScript.newPage();
  await p.goto(base + '/login?next=%2Faccount%2Freports');
  await p.locator('[name=email]').fill('lin.an@campus.example');
  await p.locator('[name=password]').fill('fixture-password');
  await p.locator('form[action="/login"] button').click();
  await p.getByText('rp-private-fixture').waitFor();
  await p.goto(base + '/account/moderation-actions');
  await p.getByText('PRIVATE-MODERATION-REASON', {exact: false}).waitFor();
  results.push({width: 390, javascript: false, navigation: true});
  await noScript.close();
  return results;
}
