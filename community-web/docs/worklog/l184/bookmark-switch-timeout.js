async page => {
  const context = await page.context().browser().newContext({viewport: {width: 390, height: 844}});
  const p = await context.newPage(), base = 'http://127.0.0.1:18972';
  await p.goto(base + '/login?next=%2Faccount%2Fbookmarks');
  await p.locator('[name=email]').fill('lin.an@campus.example');
  await p.locator('[name=password]').fill('fixture-password');
  await p.locator('form[action="/login"] button').click();
  await p.getByRole('heading', {name: '我的收藏'}).waitFor();
  await p.route('**/api/v1/me/notifications/summary', async route => {
    await new Promise(resolve => setTimeout(resolve, 12000));
    await route.continue().catch(() => {});
  });
  const start = Date.now();
  await p.evaluate(() => window.dispatchEvent(new Event('focus')));
  await p.getByRole('button', {name: '重试核对账号'}).waitFor({timeout: 14000});
  const elapsed = Date.now() - start;
  if (elapsed < 9000 || elapsed > 14000) throw new Error(`unexpected timeout ${elapsed}`);
  if (!await p.locator('[data-private-owner]').isHidden()) throw new Error('timeout did not hide bookmarks');
  await p.unroute('**/api/v1/me/notifications/summary');
  await p.getByRole('button', {name: '重试核对账号'}).click();
  await p.getByRole('heading', {name: '我的收藏'}).waitFor();
  await context.close();
  return {elapsedMs: elapsed, retry: true};
}
