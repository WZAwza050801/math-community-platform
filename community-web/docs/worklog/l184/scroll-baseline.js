async page => {
  const base = 'http://127.0.0.1:18999', results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}});
    const p = await context.newPage();
    await p.goto(base + '/search?q=' + encodeURIComponent('合成讨论') + '&scope=discussion');
    await p.locator('[data-list-more]').click();
    await p.waitForFunction(() => document.querySelectorAll('[data-list-content] li').length > 20);
    const items = p.locator('[data-list-content] li');
    const lastLink = items.last().locator('a');
    await lastLink.scrollIntoViewIfNeeded();
    const before = await p.evaluate(() => ({y: window.scrollY, count: document.querySelectorAll('[data-list-content] li').length}));
    await lastLink.click();
    await p.goBack();
    await p.waitForLoadState('domcontentloaded');
    await p.waitForTimeout(500);
    const after = await p.evaluate(() => ({y: window.scrollY, count: document.querySelectorAll('[data-list-content] li').length}));
    results.push({width, before, after});
    await context.close();
  }
  return results;
}
