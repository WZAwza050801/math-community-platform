async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18926', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=/account/notifications');
    await p.locator('[name=email]').fill('lin.an@campus.example');
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + '/account/notifications'), p.locator('form[action="/login"] button').click()]);
    await p.locator('[data-private-owner]').waitFor({state: 'visible'});
    const section = p.locator('section').filter({hasText: '主题审核有了结果。'}).first();
    const link = section.getByRole('link', {name: '查看我的投稿'});
    if (await link.getAttribute('href') !== '/account/posts') throw new Error('unexpected review target');
    await p.screenshot({path: `docs/worklog/l184/submission-notice-${browser.browserType().name()}-${width}.png`});
    await Promise.all([p.waitForURL(base + '/account/posts'), link.click()]);
    await p.getByText('合成退回原因', {exact: false}).first().waitFor();
    results.push({width, result: '本人发表展示退回原因'});
    await context.close();
  }
  return results;
}
