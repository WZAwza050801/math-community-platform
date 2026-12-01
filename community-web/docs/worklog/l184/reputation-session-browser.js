async page => {
  const browser = page.context().browser();
  const base = 'http://127.0.0.1:18954';
  const assert = (value, message) => { if (!value) throw new Error(message); };
  const results = [];
  async function login(p, email, next) {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + next), p.locator('form[action="/login"] button').click()]);
  }
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const a = await context.newPage();
    const b = await context.newPage();
    await login(a, 'qiao.bei@outside.example', '/account/reputation');
    const reason = a.getByText('PRIVATE-REPUTATION-REASON');
    await reason.waitFor();
    const input = a.locator('form[action="/account/appeals"] textarea');
    await input.fill('尚未提交的申诉理由');
    await a.route('**/api/v1/me/notifications/summary', route => route.abort());
    await a.evaluate(() => window.dispatchEvent(new Event('focus')));
    await a.getByText('暂时无法核对账号，风评与申诉已隐藏。').waitFor({timeout: 3000});
    assert(await reason.isHidden(), 'private reason visible during failed verification');
    await a.unroute('**/api/v1/me/notifications/summary');
    await a.getByRole('button', {name: '重试核对账号'}).click();
    await reason.waitFor();
    assert(await input.inputValue() === '尚未提交的申诉理由', 'unsent input lost after retry');
    assert(await a.locator('[data-private-owner] h1').evaluate(el => el === document.activeElement), 'retry focus');
    await login(b, 'lin.an@campus.example', '/account');
    const other = await b.request.get(base + '/api/v1/me/reputation');
    assert(other.ok() && !(await other.text()).includes('PRIVATE-REPUTATION-REASON'), 'other account API leaked private reason');
    await a.bringToFront();
    await a.getByText('当前账号已变化，请重新打开风评与申诉。').waitFor();
    assert(await reason.isHidden(), 'private reason remains visible after account change');
    assert(await input.inputValue() === '尚未提交的申诉理由', 'unsent input was cleared');
    assert(await a.locator('header .account').isHidden(), 'old identity remains visible');
    await a.locator('[data-private-session-status]').screenshot({path: `docs/worklog/l184/reputation-session-${browser.browserType().name()}-${width}.png`});
    const reopen = a.getByRole('link', {name: '重新打开风评与申诉'});
    await reopen.focus();
    await Promise.all([a.waitForNavigation(), a.keyboard.press('Enter')]);
    assert(await a.getByText('PRIVATE-REPUTATION-REASON').count() === 0, 'other account can read old decision');
    await a.goBack();
    await a.waitForFunction(() => {
      const message = document.querySelector('[data-private-session-message]');
      const owner = document.querySelector('[data-private-owner]');
      return location.pathname === '/login' || message?.textContent.includes('当前账号已变化') || (owner?.dataset.privateOwner === 'lin-an' && !owner.hidden);
    });
    assert(await reason.isHidden(), 'browser back revealed the old account');
    results.push({width, retry: true, inputPreserved: true, accountChange: true});
    await context.close();
    const historyContext = await browser.newContext({viewport: {width, height: 844}});
    const x = await historyContext.newPage(), y = await historyContext.newPage();
    await login(x, 'qiao.bei@outside.example', '/account/reputation');
    await x.getByText('PRIVATE-REPUTATION-REASON').waitFor();
    await x.goto(base + '/account');
    await login(y, 'lin.an@campus.example', '/account');
    await x.goBack();
    await x.waitForFunction(() => {
      const message = document.querySelector('[data-private-session-message]');
      const owner = document.querySelector('[data-private-owner]');
      return location.pathname === '/login' || message?.textContent.includes('当前账号已变化') || (owner?.dataset.privateOwner === 'lin-an' && !owner.hidden);
    });
    assert(await x.getByText('PRIVATE-REPUTATION-REASON').isHidden(), 'history revealed old private reason');
    await historyContext.close();
  }
  const noJs = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const p = await noJs.newPage();
  await login(p, 'qiao.bei@outside.example', '/account/reputation');
  await p.getByText('PRIVATE-REPUTATION-REASON').waitFor();
  assert(await p.locator('form[action="/account/appeals"] textarea').isVisible(), 'no-JS form unavailable');
  await noJs.close();
  return results;
}
