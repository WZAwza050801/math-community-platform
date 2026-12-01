async page => {
  const browser = page.context().browser();
  const base = 'http://127.0.0.1:18932';
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    for (const js of [true, false]) {
      const context = await browser.newContext({viewport: {width, height: 844}, javaScriptEnabled: js});
      const p = await context.newPage();
      await p.goto(base + '/login');
      await p.locator('[name=email]').fill('lin.an@campus.example');
      await p.locator('[name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button').click();
      for (const path of ['/account/bookmarks?sort=new', '/account/following?scope=author']) {
        await p.goto(base + path);
        const content = p.locator('[data-list-content]');
        const more = p.locator('[data-list-more]');
        const status = p.locator('[data-list-status]');
        const initial = await content.locator(':scope > *').count();
        assert(initial === 20, `${path}: expected 20, got ${initial}`);
        if (!js) {
          await more.focus();
          await Promise.all([p.waitForURL(/cursor=/), p.keyboard.press('Enter')]);
          assert(await content.locator(':scope > *').count() === 5, `${path}: native next`);
          continue;
        }
        await p.route('**/account/*?*cursor=*', route => route.fulfill({status: 500, body: 'offline'}), {times: 1});
        await more.focus();
        await p.keyboard.press('Enter');
        await status.filter({hasText: '加载失败'}).waitFor();
        assert(await more.evaluate(el => document.activeElement === el), `${path}: failure focus`);
        assert(await content.locator(':scope > *').count() === 20, `${path}: failure removed items`);
        await p.keyboard.press('Enter');
        await status.filter({hasText: '没有更多'}).waitFor();
        assert(await content.locator(':scope > *').count() === 25, `${path}: missing final results`);
        assert(await more.isHidden(), `${path}: next link visible`);
        assert(await status.evaluate(el => document.activeElement === el), `${path}: final focus`);
        await p.screenshot({path: `docs/worklog/l184/social-focus-${browser.browserType().name()}-${path.includes('bookmarks') ? 'bookmarks' : 'following'}-${width}.png`});
        await p.goto(base + path);
        await p.route('**/account/*?*cursor=*', async route => {
          await new Promise(resolve => setTimeout(resolve, 700));
          await route.continue();
        }, {times: 1});
        await more.focus();
        await p.keyboard.press('Enter');
        await status.filter({hasText: '正在加载'}).waitFor();
        const target = p.locator('article[data-private-owner] .crumb a');
        await target.focus();
        assert(await target.evaluate(el => document.activeElement === el), `${path}: could not move focus`);
        await status.filter({hasText: '没有更多'}).waitFor();
        assert(await target.evaluate(el => document.activeElement === el), `${path}: stole focus`);
      }
      await p.goto(base + '/login');
      await p.locator('[name=email]').fill('qiao.bei@outside.example');
      await p.locator('[name=password]').fill('fixture-password');
      await p.locator('form[action="/login"] button').click();
      for (const path of ['/account/bookmarks', '/account/following?scope=author']) {
        await p.goto(base + path);
        assert(!(await p.locator('main').innerText()).includes('键盘验收 9300'), `${path}: leaked another user's list`);
      }
      results.push({width, javascript: js, twoLists: 'passed', accountIsolation: 'passed'});
      await context.close();
    }
  }
  return results;
}
