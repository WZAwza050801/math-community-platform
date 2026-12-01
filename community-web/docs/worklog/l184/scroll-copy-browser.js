async page => {
  const base = 'http://127.0.0.1:18999', results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}});
    const first = await context.newPage(), second = await context.newPage();
    const search = base + '/search?q=' + encodeURIComponent('合成讨论') + '&scope=discussion';
    await first.goto(search);
    await second.goto(search);
    await first.locator('[data-list-more]').click();
    await first.waitForFunction(() => document.querySelectorAll('[data-list-content] li').length === 40);
    const last = first.locator('[data-list-content] li a').last();
    await last.scrollIntoViewIfNeeded();
    const before = await first.evaluate(() => window.scrollY);
    await Promise.all([first.waitForURL('**/discussions/**'), last.click()]);
    await first.goBack();
    await first.waitForFunction(() => document.querySelectorAll('[data-list-content] li').length === 40);
    await first.waitForFunction(y => Math.abs(window.scrollY - y) <= 3, before);
    if (await second.locator('[data-list-content] li').count() !== 20) throw new Error('another tab state changed');
    await first.screenshot({path: `docs/worklog/l184/scroll-restored-${width}.png`});

    await Promise.all([
      first.waitForEvent('load'),
      first.evaluate(() => {
        window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}));
        window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}));
      }),
    ]);
    await first.waitForFunction(() => document.querySelectorAll('[data-list-content] li').length === 40);
    await first.waitForFunction(y => Math.abs(window.scrollY - y) <= 3, before);

    await Promise.all([first.waitForURL('**/discussions/**'), first.locator('[data-list-content] li a').last().click()]);
    await first.route('**/search?*cursor=*', route => route.fulfill({status: 409, contentType: 'text/html',
      body: '<main><p class="state error"><a href="/search?q=expired">重新搜索</a></p></main>'}), {times: 1});
    await first.goBack();
    await first.getByRole('status').filter({hasText: '结果已更新'}).waitFor();
    if (await first.locator('[data-list-content] li').count() !== 20) throw new Error('expired cached content exposed');
    if (!await first.getByRole('link', {name: '重新查询'}).count()) throw new Error('no recovery link');
    await first.goto(search);
    await first.locator('[data-list-more]').click();
    await first.waitForFunction(() => document.querySelectorAll('[data-list-content] li').length === 40);
    await first.locator('[data-list-more]').click();
    await first.getByRole('status').filter({hasText: '没有更多了'}).waitFor();
    const finalCount = await first.locator('[data-list-content] li').count();
    await Promise.all([first.waitForURL('**/discussions/**'), first.locator('[data-list-content] li a').last().click()]);
    await first.goBack();
    await first.getByRole('status').filter({hasText: '没有更多了'}).waitFor();
    if (await first.locator('[data-list-content] li').count() !== finalCount) throw new Error('last page was not restored');
    await context.close();

    const failContext = await page.context().browser().newContext({viewport: {width, height: 844}});
    await failContext.addInitScript(() => Object.defineProperty(navigator, 'clipboard', {value: {writeText: async () => { throw Error('denied'); }}}));
    const failed = await failContext.newPage();
    await failed.goto(base + '/discussions/102?postNumber=3');
    const floor = failed.locator('#post-3');
    await floor.getByRole('button', {name: '复制楼层链接'}).click();
    const fallback = floor.getByRole('textbox', {name: '楼层链接，选择后手动复制'});
    const url = await fallback.inputValue();
    if (url !== base + '/discussions/102?postNumber=3#post-3') throw new Error('incorrect fallback');
    if (!await fallback.evaluate(el => document.activeElement === el && el.selectionEnd === el.value.length)) throw new Error('fallback not selected');
    await failed.screenshot({path: `docs/worklog/l184/floor-copy-${width}.png`});
    await failContext.close();

    const okContext = await page.context().browser().newContext({viewport: {width, height: 844}});
    await okContext.addInitScript(() => Object.defineProperty(navigator, 'clipboard', {value: {writeText: async value => { window.copiedFloor = value; }}}));
    const copied = await okContext.newPage();
    await copied.goto(base + '/discussions/102?postNumber=3');
    await copied.locator('#post-3').getByRole('button', {name: '复制楼层链接'}).focus();
    await copied.keyboard.press('Enter');
    await copied.locator('#post-3').getByRole('status').filter({hasText: '已复制'}).waitFor();
    if (await copied.evaluate(() => window.copiedFloor) !== url) throw new Error('incorrect clipboard URL');
    await okContext.close();

    const noJs = await page.context().browser().newContext({viewport: {width, height: 844}, javaScriptEnabled: false});
    const plain = await noJs.newPage();
    await plain.goto(base + '/discussions/102?postNumber=3');
    if (await plain.locator('#post-3').getByRole('link', {name: '这一楼的链接'}).getAttribute('href') !== '/discussions/102?postNumber=3#post-3') throw new Error('plain link missing');
    await noJs.close();
    results.push({width, scroll: 'restored', finalCount, tabIsolation: 'ok', simulatedBfcache: 'revalidated', expired: 'requery', clipboard: 'success and fallback', noJs: 'link retained'});
  }
  return results;
}
