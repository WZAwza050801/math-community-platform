async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18925', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=/account/notifications');
    await p.locator('[name=email]').fill('qiao.bei@outside.example');
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + '/account/notifications'), p.locator('form[action="/login"] button').click()]);
    await p.locator('[data-private-owner]').waitFor({state: 'visible'});
    const section = p.locator('section').filter({hasText: '你的回复已通过审核。'}).first();
    const link = section.getByRole('link', {name: '查看我的回复'});
    if (await link.getAttribute('href') !== '/account/posts#my-replies') throw new Error('wrong review link');
    await Promise.all([p.waitForURL(base + '/account/posts#my-replies'), link.click()]);
    await p.locator('[data-private-owner]').waitFor({state: 'visible'});
    await p.getByText('审核通过的合成回复', {exact: false}).first().waitFor();
    const box = await p.locator('#my-replies').boundingBox();
    const viewport = p.viewportSize();
    if (!box || box.y + box.height <= 0 || box.y >= viewport.height) throw new Error(`reply heading outside viewport: ${JSON.stringify(box)}`);
    await p.screenshot({path: `docs/worklog/l184/reply-notice-${browser.browserType().name()}-${width}.png`});
    await p.evaluate(() => window.scrollTo(0, 0));
    await Promise.all([
      p.waitForResponse(response => response.url().endsWith('/api/v1/me/notifications/summary')),
      p.evaluate(() => window.dispatchEvent(new Event('focus'))),
    ]);
    await p.locator('[data-private-owner]').waitFor({state: 'visible'});
    if (await p.evaluate(() => window.scrollY) > 1) throw new Error('repeated session check changed scroll position');
    const other = await context.newPage();
    await other.goto(base + '/login?next=/account');
    await other.locator('[name=email]').fill('lin.an@campus.example');
    await other.locator('[name=password]').fill('fixture-password');
    await Promise.all([other.waitForURL(base + '/account'), other.locator('form[action="/login"] button').click()]);
    await p.bringToFront();
    await p.getByText('当前账号已变化，请重新打开我的发表。').waitFor();
    if (!(await p.locator('[data-private-owner]').isHidden())) throw new Error('old account content visible');
    results.push({width, headingY: box.y, repeatCheck: 'scroll preserved', switchedAccount: 'old content hidden'});
    await context.close();
  }
  return results;
}
