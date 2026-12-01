async page => {
  const base = 'http://127.0.0.1:18951', browser = page.context().browser(), results = [];
  const assert = (v, m) => { if (!v) throw new Error(m); };
  async function login(p, email, next = '/account') {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + next), p.locator('form[action="/login"] button').click()]);
  }
  for (const width of [1100, 390]) {
    const c = await browser.newContext({viewport: {width, height: 844}});
    const a = await c.newPage(), b = await c.newPage();
    await login(a, 'qiao.bei@outside.example', '/discussions/102?postNumber=3');
    await a.waitForFunction(() => !!sessionStorage.getItem('community:recent:v1:qiao-bei'));
    await a.route('**/api/v1/me/notifications/summary', route => route.abort());
    await a.route('**/api/v1/me/recent-reading/resolve', route => route.abort());
    await a.goto(base + '/account');
    await a.getByText('暂时无法核对账号，账号信息和账号操作已隐藏。').waitFor({timeout: 3000});
    assert(await a.locator('[data-private-owner]').isHidden(), 'unverified identity visible');
    assert(await a.locator('form[action="/logout"]').isHidden(), 'unverified logout visible');
    await a.getByText('暂时无法核对记录', {exact: false}).waitFor();
    assert(await a.locator('[data-appearance-mode]').isEnabled(), 'local appearance disabled offline');
    await a.screenshot({path: `docs/worklog/l184/account-session-failure-${browser.browserType().name()}-${width}.png`, fullPage: true});
    await a.locator('[data-appearance-mode]').selectOption('dark');
    await a.getByRole('button', {name: '清空最近阅读'}).click();
    await a.getByText('当前会话还没有阅读记录。').waitFor();
    await a.unrouteAll({behavior: 'wait'});
    await a.getByRole('button', {name: '重试核对账号'}).click();
    await a.locator('[data-private-owner]').waitFor();
    assert(await a.locator('[data-appearance-mode]').inputValue() === 'dark', 'appearance changed on retry');
    assert(await a.locator('[data-private-owner] h1').evaluate(el => document.activeElement === el), 'retry focus');
    await a.goto(base + '/discussions/102?postNumber=3');
    await a.waitForFunction(() => !!sessionStorage.getItem('community:recent:v1:qiao-bei'));
    await a.goto(base + '/account');
    await a.locator('[data-recent-list] a').first().waitFor();
    await login(b, 'lin.an@campus.example');
    await a.bringToFront();
    await a.getByText('当前账号已变化，请重新打开个人中心。').waitFor();
    assert(await a.locator('[data-private-owner]').isHidden(), 'old identity visible');
    assert(await a.locator('[data-private-session-part]').first().isHidden(), 'old navigation visible');
    assert(await a.locator('form[action="/logout"]').isHidden(), 'old logout visible');
    assert(await a.locator('[data-appearance-mode]').isVisible(), 'local appearance unavailable after switch');
    await a.getByText('账号已变化，请刷新页面。').waitFor();
    assert(await a.locator('[data-recent-list] a').count() === 0, 'old reading history visible after switch');
    assert(await a.locator('[data-recent-clear]').isHidden(), 'old reading history could be cleared after switch');
    await a.locator('[data-private-session-status]').screenshot({path: `docs/worklog/l184/account-session-${browser.browserType().name()}-${width}.png`});
    const reopen = a.getByRole('link', {name: '重新打开个人中心'});
    await reopen.focus();
    await Promise.all([a.waitForNavigation(), a.keyboard.press('Enter')]);
    assert(await a.locator('[data-private-owner]').getAttribute('data-private-owner') === 'lin-an', 'reopened wrong account');
    results.push({width, offlineSettings: true, offlineClear: true, switchHidden: true});
    await c.close();
  }
  const noJs = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const p = await noJs.newPage();
  await login(p, 'qiao.bei@outside.example');
  assert(await p.locator('main h1').isVisible(), 'no-JS account hidden');
  assert(await p.locator('form[action="/logout"] button').isVisible(), 'no-JS logout hidden');
  await noJs.close();
  return results;
}
