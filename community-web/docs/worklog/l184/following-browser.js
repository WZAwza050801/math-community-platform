async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) for (const js of [true, false]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: js, viewport: { width, height: 844 } });
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18995/account/following');
    assert(p.url().includes('/login?'), 'guest redirected');
    await p.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button').click();
    assert(p.url().endsWith('/account/following'), 'return to feed');
    await p.getByRole('link', { name: '关注用户' }).click();
    assert((await p.locator('main').textContent()).includes('暂无可见动态'), 'no followed authors');
    await p.getByRole('link', { name: '我的收藏' }).click();
    await p.locator('form[action="/account/following"] [name=sort]').selectOption('saved');
    await p.locator('form[action="/account/following"] button').click();
    assert(await p.locator('[data-list-content] > .topic-row').count() === 20, 'saved first page');
    assert((await p.locator('[data-list-content]').textContent()).includes('默认'), 'group displayed');
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no horizontal overflow');
    await p.screenshot({ path: `docs/worklog/l184/following-${width}-${js ? 'js' : 'nojs'}.png` });
    await p.locator('[data-following-next]').click();
    if (js) {
      await p.getByRole('status').filter({ hasText: '没有更多了' }).waitFor();
      assert(await p.locator('[data-list-content] > .topic-row').count() === 25, 'append next');
    } else {
      assert(await p.locator('[data-list-content] > .topic-row').count() === 5 && p.url().includes('cursor='), 'native next');
    }
    await p.goto('http://127.0.0.1:18995/login');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button').click();
    await p.goto('http://127.0.0.1:18995/account/following?scope=author');
    assert(await p.locator('[data-list-content] > .topic-row').count() === 20, 'second account followed author');
    await p.getByRole('link', { name: '我的收藏' }).click();
    assert((await p.locator('main').textContent()).includes('暂无可见动态'), 'saved private');
    results.push({ width, javascript: js, scopes: true, pagination: true, twoAccounts: true });
    await context.close();
  }
  return results;
}
