async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18972', results = [];
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}, javaScriptEnabled: false});
    const p = await context.newPage();
    await p.goto(base + '/login?next=%2Faccount%2Fnotifications');
    await p.locator('[name=email]').fill('lin.an@campus.example');
    await p.locator('[name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button[type="submit"]').click();
    await p.getByText('fixture system notification').waitFor();
    const system = p.getByRole('link', {name: '系统', exact: true});
    await system.focus();
    await Promise.all([p.waitForNavigation(), p.keyboard.press('Enter')]);
    assert(await p.getByText('fixture system notification').count() === 1, 'system notice missing');
    await p.getByRole('link', {name: '只看未读'}).click();
    assert(await p.getByText('当前筛选条件下没有未读通知。').count() === 1, 'unread empty state');
    assert(await p.getByText('还没有通知。').count() === 0, 'unread incorrectly claims no notifications');
    await p.locator('article').screenshot({path: `docs/worklog/l184/notice-empty-${browser.browserType().name()}-${width}.png`});
    await p.getByRole('link', {name: '显示全部'}).click();
    await p.getByText('fixture system notification').waitFor();
    await p.getByRole('link', {name: '提及', exact: true}).click();
    assert(await p.getByText('当前筛选条件下没有通知。').count() === 1, 'category empty state');
    const bad = await p.goto(base + '/account/notifications?unread=invalid');
    assert(bad.status() === 422 && await p.getByText('通知筛选条件无效。').count() === 1, 'invalid filter');
    assert(await p.locator('p.empty').count() === 0, 'error incorrectly claims no notifications');
    results.push({width, javascript: false, keyboard: true, filters: true, invalid: 422});
    await context.close();
  }
  return results;
}
