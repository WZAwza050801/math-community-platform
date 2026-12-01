async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18929', results = [];
  const assert = (value, message) => { if (!value) throw new Error(message); };
  async function login(p, email, next = '/account') {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + next), p.locator('form[action="/login"] button').click()]);
  }
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const a = await context.newPage(), b = await context.newPage();
    await login(a, 'lin.an@campus.example', '/account/posts');
    const privatePage = a.locator('[data-private-owner]');
    await privatePage.waitFor({state: 'visible'});
    await a.getByText('PRIVATE-PENDING-REPLY', {exact: false}).waitFor();
    const field = a.locator('textarea[data-private-draft-field]');
    const originalToken = await a.locator('form[action*="/revisions"] [name=writeCsrf]').inputValue();
    const draft = '<script>window.postsDraftExecuted=true</script> 未提交修订';
    await field.fill(draft);
    await login(b, 'qiao.bei@outside.example');
    await a.bringToFront();
    await a.getByText('当前账号已变化，请重新打开我的发表。').waitFor();
    assert(await privatePage.isHidden() && await a.locator('header .account').isHidden(), 'old content visible');
    const recover = a.getByRole('button', {name: '核对原账号并找回主题修订'});
    await recover.click();
    await a.getByText('当前账号已变化，请重新打开我的发表。').waitFor();
    assert(await a.locator('[data-private-draft-result]').isHidden(), 'wrong user saw draft');
    await b.goto(base + '/account/posts');
    assert(!(await b.locator('main').innerText()).includes('PRIVATE-SUBMISSION-TITLE'), 'server showed another account content');

    await login(b, 'lin.an@campus.example');
    await a.bringToFront();
    await a.route('**/api/v1/me/notifications/summary', route => route.abort(), {times: 1});
    await recover.click();
    await a.getByText('暂时无法核对原账号，主题修订文字仍已隐藏。').waitFor();
    assert(await a.locator('[data-private-draft-result]').isHidden() && await recover.isVisible(), 'network failure');
    await a.unrouteAll({behavior: 'wait'});
    let captured = false;
    await a.route('**/api/v1/me/notifications/summary', async route => {
      const response = await route.fetch(); captured = true;
      await new Promise(resolve => setTimeout(resolve, 1000));
      await route.fulfill({response}).catch(() => {});
    }, {times: 1});
    await recover.click();
    await a.waitForFunction(() => document.querySelector('[data-private-session-status]')?.getAttribute('aria-busy') === 'true');
    await login(b, 'qiao.bei@outside.example');
    await a.bringToFront();
    await a.waitForTimeout(1300);
    assert(captured && await a.locator('[data-private-draft-result]').isHidden(), 'stale response exposed draft');
    await a.unrouteAll({behavior: 'wait'});

    await login(b, 'lin.an@campus.example');
    await a.bringToFront();
    await recover.click();
    const recovered = a.locator('[data-private-draft-result]');
    await recovered.waitFor();
    assert(await recovered.locator('textarea').inputValue() === draft, 'draft changed');
    assert(await privatePage.isHidden() && await a.evaluate(() => !window.postsDraftExecuted), 'old page or script exposed');
    assert(await a.locator('[data-private-session-reopen]').getAttribute('target') === '_blank', 'old tab would be replaced');
    await recovered.screenshot({path: `docs/worklog/l184/posts-session-${browser.browserType().name()}-${width}.png`});
    const popupPromise = a.waitForEvent('popup');
    await a.locator('[data-private-session-reopen]').click();
    const fresh = await popupPromise;
    await fresh.waitForURL(base + '/account/posts');
    await fresh.locator('[data-private-owner]').waitFor({state: 'visible'});
    const newToken = await fresh.locator('form[action*="/revisions"] [name=writeCsrf]').inputValue();
    assert(newToken !== originalToken, 'old form token was reused');
    assert(await fresh.locator('textarea[data-private-draft-field]').inputValue() === 'PRIVATE-SUBMISSION-BODY', 'fresh server state changed');
    await fresh.close();
    await login(b, 'qiao.bei@outside.example');
    await a.bringToFront();
    await a.waitForTimeout(300);
    assert(await recovered.isHidden(), 'recovered content visible after switching again');
    await context.close();

    for (const clear of [false, true]) {
      const c = await browser.newContext({viewport: {width, height: 844}});
      const x = await c.newPage(), y = await c.newPage();
      await login(x, 'lin.an@campus.example', '/account/posts');
      await x.locator('[data-private-owner]').waitFor({state: 'visible'});
      if (clear) await x.locator('textarea[data-private-draft-field]').fill('');
      await login(y, 'qiao.bei@outside.example');
      await x.bringToFront();
      await x.getByText('当前账号已变化，请重新打开我的发表。').waitFor();
      const button = x.locator('[data-private-draft-recover]');
      assert(clear ? await button.isVisible() : await button.isHidden(), 'unchanged or cleared revision detection');
      if (clear) {
        await login(y, 'lin.an@campus.example');
        await x.bringToFront();
        await button.click();
        await x.locator('[data-private-draft-result]').waitFor();
        assert(await x.locator('[data-private-draft-result] textarea').inputValue() === '', 'cleared draft not preserved');
      }
      await c.close();
    }
    const plain = await browser.newContext({viewport: {width, height: 844}, javaScriptEnabled: false});
    const p = await plain.newPage();
    await login(p, 'lin.an@campus.example', '/account/posts');
    assert(await p.getByText('PRIVATE-REVIEW-REASON', {exact: false}).isVisible(), 'no-JS owner cannot read');
    await plain.close();
    results.push({width, switch: 'protected', staleResponse: 'ignored', recovery: 'passed', emptyChange: 'passed', noJs: 'readable'});
  }
  return results;
}
