async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18972', results = [];
  for (const path of ['/account/following', '/account/notifications']) {
    const context = await browser.newContext({viewport: {width: 390, height: 844}});
    const a = await context.newPage(), b = await context.newPage();
    const login = async (p, email, next) => {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      await p.locator('[name=email]').fill(email);
      await p.locator('[name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button').click();
    };
    await login(a, 'lin.an@campus.example', path);
    const target = path.endsWith('notifications') ? a.getByText('PRIVATE-USER-A-NOTICE') : a.locator('[data-list-content] .title-link').first();
    await target.waitFor();
    await b.goto(base + '/account');
    await b.getByRole('button', {name: '退出这一台设备'}).click();
    await login(b, 'qiao.bei@outside.example', '/account');
    await a.bringToFront();
    await a.waitForTimeout(1000);
    results.push({path, staleVisible: await target.isVisible(), oldIdentityVisible: await a.locator('header .account').isVisible()});
    await context.close();
  }
  return results;
}
