async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18972', results = [];
  for (const [path, marker] of [
    ['/account/reports', 'rp-private-fixture'],
    ['/account/reports/rp-private-fixture', 'rp-private-fixture'],
    ['/account/moderation-actions', 'PRIVATE-MODERATION-REASON'],
  ]) {
    const context = await browser.newContext({viewport: {width: 390, height: 844}});
    const a = await context.newPage(), b = await context.newPage();
    async function login(p, email, next) {
      await p.goto(base + '/login?next=' + encodeURIComponent(next));
      await p.locator('[name=email]').fill(email);
      await p.locator('[name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button').click();
    }
    await login(a, 'lin.an@campus.example', path);
    await a.getByText(marker, {exact: false}).first().waitFor();
    await login(b, 'qiao.bei@outside.example', '/account');
    await a.bringToFront();
    await a.waitForTimeout(1000);
    results.push({path, staleVisible: await a.getByText(marker, {exact: false}).first().isVisible()});
    await context.close();
  }
  return results;
}
