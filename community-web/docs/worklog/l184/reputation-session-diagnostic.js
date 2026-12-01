async page => {
  const context = await page.context().browser().newContext();
  const a = await context.newPage(), b = await context.newPage();
  const base = 'http://127.0.0.1:18954';
  async function login(p, email, next) {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + next), p.locator('form[action="/login"] button').click()]);
  }
  await login(a, 'qiao.bei@outside.example', '/account/reputation');
  await a.getByText('PRIVATE-REPUTATION-REASON').waitFor();
  await login(b, 'lin.an@campus.example', '/account');
  await a.bringToFront();
  await a.waitForTimeout(1000);
  const oldReasonVisible = await a.getByText('PRIVATE-REPUTATION-REASON').isVisible();
  await context.close();
  return {oldReasonVisible};
}
