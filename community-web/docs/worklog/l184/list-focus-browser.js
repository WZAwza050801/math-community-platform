async page => {
  const assert = (value, message) => { if (!value) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}, reducedMotion: 'reduce'});
    const p = await context.newPage();
    const url = 'http://127.0.0.1:18953/search?q=%E5%90%88%E6%88%90&scope=discussion';
    await p.goto(url);
    const more = p.locator('[data-list-more]');
    const status = p.locator('[data-list-status]');
    const initial = await p.locator('[data-list-content] > *').count();
    assert(initial === 20, `expected 20 initial results, got ${initial}`);
    await more.focus();
    await p.keyboard.press('Enter');
    await status.filter({hasText: '已加载更多'}).waitFor();
    assert(await more.evaluate(el => document.activeElement === el), 'focus lost after append');
    await p.keyboard.press('Enter');
    await status.filter({hasText: '没有更多'}).waitFor();
    assert(await more.isHidden(), 'last page should hide link');
    assert(await status.evaluate(el => document.activeElement === el), 'focus lost at last page');
    assert(await p.locator('[data-list-content] > *').count() === 45, 'missing results');
    await p.screenshot({path: `docs/worklog/l184/list-focus-${page.context().browser().browserType().name()}-${width}.png`});

    await p.goto(url);
    await p.route('**/search?*cursor=*', route => route.fulfill({status: 500, body: 'unavailable'}), {times: 1});
    await more.focus();
    await p.keyboard.press('Enter');
    await status.filter({hasText: '加载失败'}).waitFor();
    assert(await more.evaluate(el => document.activeElement === el), 'focus lost after failure');
    assert(await p.locator('[data-list-content] > *').count() === initial, 'failure removed existing results');
    await p.keyboard.press('Enter');
    await status.filter({hasText: '已加载更多'}).waitFor();

    await p.route('**/search?*cursor=*', async route => {
      await new Promise(resolve => setTimeout(resolve, 700));
      await route.continue();
    }, {times: 1});
    await more.focus();
    await p.keyboard.press('Enter');
    await status.filter({hasText: '正在加载'}).waitFor();
    const search = p.locator('main input[name=q]');
    await search.focus();
    await status.filter({hasText: '没有更多'}).waitFor();
    assert(await search.evaluate(el => document.activeElement === el), 'stole focus after user moved away');
    for (const path of ['/discussions?sort=new&community=number-theory', '/communities/number-theory?sort=new']) {
      await p.goto('http://127.0.0.1:18953' + path);
      const nextPage = p.locator('[data-list-more]');
      for (let count = 0; count < 4 && await nextPage.isVisible(); count++) {
        await nextPage.focus();
        await p.keyboard.press('Enter');
        await p.waitForFunction(() => !document.querySelector('[data-list-more]').hasAttribute('aria-busy'));
      }
      assert(await nextPage.isHidden(), `did not reach end on ${path}`);
      assert(await p.locator('[data-list-status]').evaluate(el => document.activeElement === el), `focus lost on ${path}`);
    }
    results.push({width, initial, total: 45, keyboard: 'passed', delayedFocus: 'passed'});
    await context.close();
    const noJs = await page.context().browser().newContext({viewport: {width, height: 844}, javaScriptEnabled: false});
    const nativePage = await noJs.newPage();
    await nativePage.goto(url);
    await nativePage.locator('[data-list-more]').focus();
    await Promise.all([nativePage.waitForURL(/cursor=/), nativePage.keyboard.press('Enter')]);
    assert(await nativePage.locator('[data-list-content] > *').count() > 0, 'native pagination failed');
    await noJs.close();
  }
  return results;
}
