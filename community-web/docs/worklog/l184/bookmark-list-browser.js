async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) for (const js of [true, false]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: js, viewport: { width, height: 844 } });
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18994/login');
    await p.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button').click();
    await p.goto('http://127.0.0.1:18994/account/bookmarks');
    const filter = p.locator('form[method=get][action="/account/bookmarks"]');
    await filter.locator('[name=group]').selectOption('default');
    await filter.locator('[name=q]').fill('合成');
    await filter.locator('[name=sort]').selectOption('new');
    await filter.getByRole('button', { name: '筛选' }).click();
    assert(await p.locator('[data-list-content] > section').count() === 20, 'first page');
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no horizontal overflow');
    await p.screenshot({ path: `docs/worklog/l184/bookmark-list-${width}-${js ? 'js' : 'nojs'}.png` });
    if (js) {
      await p.locator('[data-bookmarks-next]').click();
      await p.getByRole('status').filter({ hasText: '没有更多了' }).waitFor();
      assert(await p.locator('[data-list-content] > section').count() === 25, 'append final page');
    } else {
      await p.locator('[data-bookmarks-next]').click();
      assert(await p.locator('[data-list-content] > section').count() === 5, 'native next');
      assert(p.url().includes('cursor=') && p.url().includes('group=default'), 'filter URL');
    }
    results.push({ width, javascript: js, first: 20, second: 5, filter: true });
    await context.close();
  }
  return results;
}
