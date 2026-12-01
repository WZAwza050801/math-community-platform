async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ viewport: { width, height: 844 } });
    const p = await context.newPage();
    for (const path of ['/discussions?sort=new&community=number-theory', '/communities/number-theory?sort=new', '/search?q=合成&scope=discussion']) {
      await p.goto('http://127.0.0.1:18990' + path);
      const list = p.locator('[data-list-content]');
      const initial = await list.locator(':scope > *').count();
      const more = p.locator('[data-list-more]');
      assert(await more.textContent() === '加载更多', 'enhancement');
      await more.click();
      await p.getByRole('status').filter({ hasText: '已加载更多' }).waitFor();
      const after = await list.locator(':scope > *').count();
      assert(after > initial, 'append results');
      assert(!p.url().includes('cursor='), 'page URL preserved');
      results.push({ width, path, initial, after });
    }
    await p.goto('http://127.0.0.1:18990/search?q=合成&scope=discussion');
    const more = p.locator('[data-list-more]');
    const firstCount = await p.locator('[data-list-content] > *').count();
    await p.route('**/search?*cursor=*', route => route.fulfill({ status: 500, body: 'unavailable' }), { times: 1 });
    await more.click();
    await p.getByRole('status').filter({ hasText: '加载失败' }).waitFor();
    assert(await p.locator('[data-list-content] > *').count() === firstCount, 'failure retained');
    await more.click();
    await p.getByRole('status').filter({ hasText: '已加载更多' }).waitFor();
    assert(await p.locator('[data-list-content] > *').count() === 40, 'retry succeeds');
    await more.click();
    await p.getByRole('status').filter({ hasText: '没有更多了' }).waitFor();
    assert(await p.locator('[data-list-content] > *').count() === 45 && await more.isHidden(), 'end');
    await p.screenshot({ path: `docs/worklog/l184/list-state-${page.context().browser().browserType().name()}-${width}.png` });

    await p.goto('http://127.0.0.1:18990/search?q=合成&scope=discussion');
    let requests = 0;
    await p.route('**/search?*cursor=*', async route => {
      requests++;
      await new Promise(resolve => setTimeout(resolve, 600));
      await route.continue().catch(() => {});
    });
    await p.locator('[data-list-more]').evaluate(node => { node.click(); node.click(); });
    await p.waitForTimeout(100);
    assert(await p.locator('[data-list-more]').getAttribute('aria-busy') === 'true', 'busy state');
    assert(await p.getByRole('status').filter({hasText: '正在加载'}).count() === 1, 'loading status');
    await p.locator('main form [name=q]').fill('另一查询');
    await p.waitForTimeout(800);
    assert(requests === 1, 'duplicate requests');
    assert(await p.locator('[data-list-content] > *').count() === 20, 'stale request discarded');
    assert((await p.locator('[data-list-status]').textContent()).includes('筛选条件已更改'), 'changed query feedback');
    await p.unrouteAll({ behavior: 'wait' });

    await p.goto('http://127.0.0.1:18990/search?q=合成&scope=discussion');
    let emptyRequests = 0;
    await p.route('**/search?*cursor=*', route => {
      emptyRequests++;
      if (emptyRequests === 1) return route.fulfill({ body: '<main><ul data-list-content></ul><p class="state empty">暂不可见</p><a data-list-more href="/search?q=合成&scope=discussion&cursor=next">下一页</a></main>', contentType: 'text/html' });
      return route.fulfill({ body: '<main><ul data-list-content><li>第 21 条</li></ul></main>', contentType: 'text/html' });
    });
    await p.locator('[data-list-more]').click();
    await p.getByRole('status').filter({ hasText: '可以继续加载' }).waitFor();
    assert(await p.locator('[data-list-content] > *').count() === 20, 'empty page retains results');
    await p.locator('[data-list-more]').click();
    await p.getByRole('status').filter({ hasText: '没有更多了' }).waitFor();
    assert(await p.locator('[data-list-content] > *').count() === 21, '21st result appended');
    await p.unrouteAll();

    await p.goto('http://127.0.0.1:18990/search?q=合成&scope=discussion');
    await p.route('**/search?*cursor=*', route => route.fulfill({ status: 409, body: '<main><p class="state error"><a href="/search?q=合成">重新搜索</a></p></main>', contentType: 'text/html' }), { times: 1 });
    await p.locator('[data-list-more]').click();
    await p.getByRole('status').filter({ hasText: '重新查询' }).waitFor();
    assert(await p.locator('[data-list-content] > *').count() === 20, 'expired preserves existing');
    await p.getByRole('link', { name: '重新查询' }).click();
    assert(!p.url().includes('cursor='), 'expired refresh navigates');
    await context.close();
  }
  return results;
}
