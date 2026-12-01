async page => {
  const context = await page.context().browser().newContext({viewport: {width: 390, height: 844}});
  const a = await context.newPage(), b = await context.newPage(), base = 'http://127.0.0.1:18972';
  async function login(p, email, next) {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button').click();
  }
  await login(a, 'lin.an@campus.example', '/account/corrections');
  const reason = a.getByText('PRIVATE-CORRECTION-REASON', {exact: false});
  await reason.waitFor();
  await login(b, 'qiao.bei@outside.example', '/account');
  await a.bringToFront();
  await a.waitForTimeout(1000);
  const result = {reasonVisible: await reason.isVisible(), sourceVisible: await a.locator('textarea[readonly]').isVisible()};
  await context.close();
  return result;
}
