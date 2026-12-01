async page => {
  const context = await page.context().browser().newContext(), base = 'http://127.0.0.1:18952';
  const a = await context.newPage(), b = await context.newPage();
  async function login(p, email, next) {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + next), p.locator('form[action="/login"] button').click()]);
  }
  await login(a, 'qiao.bei@outside.example', '/account/blocks');
  await a.getByRole('button', {name: /解除屏蔽/}).waitFor();
  await login(b, 'lin.an@campus.example', '/account');
  await a.bringToFront();
  await a.waitForTimeout(1000);
  const oldListVisible = await a.getByRole('button', {name: /解除屏蔽/}).isVisible();
  await context.close();
  return {oldListVisible};
}
