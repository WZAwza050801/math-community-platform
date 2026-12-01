async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const current = await context.newPage();
    await current.goto('http://127.0.0.1:18990/search');
    const form = current.locator('main form[action="/search"]');
    await form.locator('[name=q]').fill('合成');
    await form.locator('[name=scope]').selectOption('discussion');
    await form.locator('[name=community]').selectOption('number-theory');
    await form.getByRole('button', { name: '搜索' }).click();
    const first = await current.locator('main ul li a').allTextContents();
    assert(first.length === 20, 'first page');
    assert(await current.locator('[data-search-next]').count() === 1, 'next page available');
    assert(await current.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'horizontal overflow');
    await current.screenshot({ path: `docs/worklog/l184/search-${width}.png` });
    await current.locator('[data-search-next]').click();
    const second = await current.locator('main ul li a').allTextContents();
    assert(second.length > 0 && second.every(title => !first.includes(title)), 'second page unique');
    await current.locator('main ul li a').first().click();
    assert(current.url().includes('/discussions/'), 'discussion link');
    await current.goBack();
    assert(current.url().includes('cursor='), 'browser back preserves page');
    await current.goto('http://127.0.0.1:18990/search?q=%E6%95%B0%E8%AE%BA&scope=community');
    assert(await current.getByRole('link', { name: '数论', exact: true }).count() > 0, 'community search');
    await current.goto('http://127.0.0.1:18990/search?q=Q-A&scope=all');
    assert(await current.locator('main ul li a').first().getAttribute('href').then(href => href.includes('/problems/Q-A')), 'exact ID');
    results.push({ width, javascript: false, first: first.length, second: second.length, community: true, exactId: true });
    await context.close();
  }
  return results;
}
