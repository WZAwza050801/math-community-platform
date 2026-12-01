async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18927', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=/account/notifications');
    await p.locator('[name=email]').fill('lin.an@campus.example');
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + '/account/notifications'), p.locator('form[action="/login"] button').click()]);
    await p.locator('[data-private-owner]').waitFor({state: 'visible'});
    const id = `web-${browser.browserType().name()}-${width}`;
    const section = p.locator('section').filter({has: p.locator(`form[action="/account/notifications/${id}/read"]`)});
    if (await section.getByRole('link', {name: '查看我的楼层更正'}).getAttribute('href') !== '/account/corrections') throw new Error('wrong link');
    await p.screenshot({path: `docs/worklog/l184/notification-mini-${browser.browserType().name()}-${width}.png`});
    await Promise.all([p.waitForURL(base + '/account/corrections'), section.getByRole('button', {name: '标为已读并打开'}).click()]);
    await p.getByText('合成审核说明', {exact: false}).first().waitFor();
    results.push({width, website: 'read and opened correction history'});
    await context.close();
  }
  return results;
}
