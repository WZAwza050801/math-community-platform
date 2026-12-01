async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18951';
  const c = await browser.newContext(), a = await c.newPage(), b = await c.newPage();
  async function login(p, email) {
    await p.goto(base + '/login?next=%2Faccount');
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + '/account'), p.locator('form[action="/login"] button').click()]);
  }
  await login(a, 'qiao.bei@outside.example');
  const oldName = await a.locator('main h1').textContent();
  await login(b, 'lin.an@campus.example');
  const newName = await b.locator('main h1').textContent();
  await a.bringToFront();
  await a.waitForTimeout(900);
  const staleNameVisible = (await a.locator('main h1').textContent()) === oldName && await a.locator('main h1').isVisible();
  const staleLogoutAvailable = await a.locator('form[action="/logout"] button').isVisible();
  await c.close();
  return {accountsDistinct: oldName !== newName, staleNameVisible, staleLogoutAvailable};
}
