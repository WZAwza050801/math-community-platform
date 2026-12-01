async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18938', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    await context.addInitScript(() => Object.defineProperty(document, 'hidden', {get: () => false}));
    const p = await context.newPage(), other = await context.newPage();
    async function login(tab, email, next) {
      await tab.goto(base + '/login?next=' + encodeURIComponent(next));
      await tab.locator('form[action="/login"] [name=email]').fill(email);
      await tab.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await tab.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
      await tab.waitForURL(url => url.pathname === next);
    }
    await login(p, 'lin.an@campus.example', '/discussions/102');
    let release, started;
    const hold = new Promise(resolve => { release = resolve; });
    const received = new Promise(resolve => { started = resolve; });
    let first = true;
    await p.route('**/discussions/102', async route => {
      if (route.request().headers()['x-discussion-view-check'] !== '1' || !first) return route.continue();
      first = false;
      try {
        const oldResponse = await route.fetch();
        started();
        await hold;
        await route.fulfill({response: oldResponse});
      } catch (_) { started(); }
    });
    await p.evaluate(() => window.dispatchEvent(new Event('focus')));
    await received;
    await p.evaluate(() => window.dispatchEvent(new Event('blur')));
    await login(other, 'wei.wei@campus.example', '/account');
    await p.evaluate(() => window.dispatchEvent(new Event('focus')));
    await p.getByText('当前账号已变化', {exact: false}).waitFor();
    release();
    await p.waitForTimeout(300);
    if (await p.locator('#post-3').isVisible() || await p.locator('header .account').isVisible()) throw new Error('late old response restored private content');
    results.push({width, lateOldResponseIgnored: true});
    await context.close();
  }
  return results;
}
