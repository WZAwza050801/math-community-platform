async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18972', results = [];
  const assert = (value, message) => { if (!value) throw new Error(message); };
  async function login(p, email, next) {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button').click();
  }
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const a = await context.newPage(), b = await context.newPage();
    a.setDefaultTimeout(5000);
    await login(a, 'lin.an@campus.example', '/account/corrections');
    const reason = a.getByText('PRIVATE-CORRECTION-REASON', {exact: false});
    await reason.waitFor();
    const source = a.locator('textarea[readonly]');
    assert(await source.inputValue() === 'PRIVATE-CORRECTION-SOURCE', 'pending source absent');
    await a.route('**/api/v1/me/notifications/summary', route => route.abort());
    await a.evaluate(() => window.dispatchEvent(new Event('focus')));
    await a.getByText('暂时无法核对账号，我的楼层更正已隐藏。').waitFor();
    assert(await reason.isHidden() && await source.isHidden(), 'failed verification exposed correction');
    await a.unroute('**/api/v1/me/notifications/summary');
    await a.getByRole('button', {name: '重试核对账号'}).click();
    await reason.waitFor();
    assert(await a.evaluate(() => document.activeElement === document.querySelector('[data-private-owner] h1')), 'retry focus lost');
    await login(b, 'qiao.bei@outside.example', '/account');
    const other = await b.request.get(base + '/api/v1/me/corrections');
    assert(other.ok() && !(await other.text()).includes('PRIVATE-CORRECTION'), 'other account read private correction');
    await a.bringToFront();
    const reopen = a.getByRole('link', {name: '重新打开我的楼层更正'});
    await reopen.waitFor();
    assert(await reason.isHidden() && await source.isHidden(), 'old account correction visible after switch');
    assert(await a.locator('header .account').isHidden(), 'old identity visible');
    await a.locator('[data-private-session-status]').screenshot({path: `docs/worklog/l184/private-corrections-${browser.browserType().name()}-${width}.png`});
    await reopen.focus();
    await Promise.all([a.waitForNavigation(), a.keyboard.press('Enter')]);
    assert(await a.getByText('PRIVATE-CORRECTION-REASON', {exact: false}).count() === 0, 'old record on new account');
    results.push({width, retry: true, sourceAndReasonHidden: true, otherAccountApi: true});
    await context.close();
  }
  const plain = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const p = await plain.newPage();
  await login(p, 'lin.an@campus.example', '/account/corrections');
  await p.getByText('PRIVATE-CORRECTION-REASON', {exact: false}).waitFor();
  assert(await p.locator('textarea[readonly]').inputValue() === 'PRIVATE-CORRECTION-SOURCE', 'no-script record unavailable');
  results.push({width: 390, javascript: false, ownRecord: true});
  await plain.close();
  return results;
}
