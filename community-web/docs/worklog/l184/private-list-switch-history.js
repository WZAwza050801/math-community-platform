async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18972', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const a = await context.newPage(), b = await context.newPage();
    async function login(p, email, next) {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      await p.locator('[name=email]').fill(email);
      await p.locator('[name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button').click();
    }
    await login(a, 'lin.an@campus.example', '/account/notifications');
    await a.getByText('PRIVATE-USER-A-NOTICE').waitFor();
    await a.goto(base + '/account');
    await login(b, 'qiao.bei@outside.example', '/account');
    await a.goBack();
    await a.waitForTimeout(1000);
    const stale = a.getByText('PRIVATE-USER-A-NOTICE');
    if (await stale.count() && await stale.isVisible()) throw new Error('history restored another account notice');
    const oldIdentity = a.locator('header .account [data-private-identity]').filter({hasText: '林安'});
    if (await oldIdentity.count() && await oldIdentity.isVisible()) throw new Error('history restored previous identity');
    results.push({width, oldNoticeVisible: false, oldIdentityVisible: false});
    await context.close();
  }
  return results;
}
