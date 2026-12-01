async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18952', results = [];
  const assert = (value, message) => { if (!value) throw new Error(message); };
  async function login(p, email, next) {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + next), p.locator('form[action="/login"] button').click()]);
  }
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const a = await context.newPage(), b = await context.newPage();
    await login(a, 'qiao.bei@outside.example', '/account/blocks');
    const entry = a.getByRole('button', {name: /解除屏蔽/});
    await entry.waitFor();
    await a.route('**/api/v1/me/notifications/summary', route => route.abort());
    await a.evaluate(() => window.dispatchEvent(new Event('focus')));
    await a.getByText('暂时无法核对账号，屏蔽管理已隐藏。').waitFor({timeout: 3000});
    assert(await entry.isHidden(), 'block list visible during failed verification');
    await a.unroute('**/api/v1/me/notifications/summary');
    await a.getByRole('button', {name: '重试核对账号'}).click();
    await entry.waitFor();
    assert(await a.locator('[data-private-owner] h1').evaluate(el => el === document.activeElement), 'retry focus');
    await login(b, 'lin.an@campus.example', '/account');
    const other = await b.request.get(base + '/api/v1/me/blocks');
    assert(other.ok() && !(await other.text()).includes('lin-an'), 'other account API revealed prior list');
    await a.bringToFront();
    await a.getByText('当前账号已变化，请重新打开屏蔽管理。').waitFor();
    assert(await entry.isHidden(), 'prior list visible after account change');
    assert(await a.locator('header .account').isHidden(), 'prior identity visible');
    await a.locator('[data-private-session-status]').screenshot({path: `docs/worklog/l184/blocks-session-${browser.browserType().name()}-${width}.png`});
    const reopen = a.getByRole('link', {name: '重新打开屏蔽管理'});
    await reopen.focus();
    await Promise.all([a.waitForNavigation(), a.keyboard.press('Enter')]);
    assert(await a.getByRole('button', {name: /解除屏蔽/}).count() === 0, 'prior block remained after reopen');
    results.push({width, retry: true, accountChange: true});
    await context.close();
  }
  const noJs = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const p = await noJs.newPage();
  await login(p, 'qiao.bei@outside.example', '/account/blocks');
  assert(await p.getByRole('button', {name: /解除屏蔽/}).isVisible(), 'no-JS form unavailable');
  await noJs.close();
  const guest = await browser.newContext();
  const denied = await guest.request.post(base + '/account/blocks/remove', {form: {handle: 'lin-an'}});
  assert(denied.status() === 401 && (await denied.text()).includes('登录'), 'guest error page changed');
  await guest.close();
  return results;
}
