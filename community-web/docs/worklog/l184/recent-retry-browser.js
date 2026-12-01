async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18972', results = [];
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}, reducedMotion: 'reduce'});
    const p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%3FpostNumber%3D3');
    await p.locator('[name=email]').fill('qiao.bei@outside.example');
    await p.locator('[name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button[type="submit"]').click();
    await p.waitForFunction(() => !!sessionStorage.getItem('community:recent:v1:qiao-bei'));
    await p.route('**/api/v1/me/recent-reading/resolve', route => route.abort());
    await p.goto(base + '/account');
    const status = p.locator('[data-recent-status]');
    await status.getByText('暂时无法核对记录', {exact: false}).waitFor();
    const retry = p.getByRole('button', {name: '重试最近阅读'});
    await retry.waitFor({state: 'visible'});
    assert(await p.locator('[data-recent-list] a').count() === 0, 'failed response exposed stale entries');
    await p.locator('[data-recent-reading]').screenshot({path: `docs/worklog/l184/recent-retry-${browser.browserType().name()}-${width}.png`});
    await p.unroute('**/api/v1/me/recent-reading/resolve');
    await retry.focus();
    await p.keyboard.press('Enter');
    await p.locator('[data-recent-list] a[href="/discussions/102?postNumber=3#post-3"]').waitFor();
    assert(await retry.isHidden(), 'retry still shown after successful resolution');
    assert(await p.evaluate(() => document.activeElement === document.querySelector('[data-recent-status]')), 'keyboard focus lost');

    await p.route('**/api/v1/me/recent-reading/resolve', async route => {
      await new Promise(resolve => setTimeout(resolve, 700));
      try { await route.continue(); } catch (_) { /* clearing aborts the older request */ }
    });
    await p.reload();
    await status.getByText('正在核对可见内容', {exact: false}).waitFor();
    await p.getByRole('button', {name: '清空最近阅读'}).click();
    await status.getByText('当前会话还没有阅读记录', {exact: false}).waitFor();
    await p.waitForTimeout(900);
    assert(await p.locator('[data-recent-list] a').count() === 0, 'cleared history returned from slow request');
    assert(await retry.isHidden(), 'aborted request showed retry');
    await p.unroute('**/api/v1/me/recent-reading/resolve');
    await p.evaluate(() => sessionStorage.setItem('community:recent:v1:qiao-bei',
      JSON.stringify([{topicId: 102, postNumber: 3, viewedAt: Date.now()}])));
    await p.route('**/api/v1/me/recent-reading/resolve', route => route.fulfill({status: 401}));
    await p.reload();
    await status.getByText('登录已失效', {exact: false}).waitFor();
    assert(await retry.isHidden() && await p.locator('[data-recent-list] a').count() === 0, 'unauthorized retry or stale link');
    await p.unroute('**/api/v1/me/recent-reading/resolve');
    results.push({width, keyboardRetry: true, slowClear: true, staleLinks: 'hidden', unauthorized: 'hidden', reducedMotion: true});
    await context.close();
  }
  const noScript = await browser.newContext({viewport: {width: 390, height: 844}, javaScriptEnabled: false});
  const plain = await noScript.newPage();
  await plain.goto(base + '/login?next=%2Faccount');
  await plain.locator('[name=email]').fill('qiao.bei@outside.example');
  await plain.locator('[name=password]').fill('fixture-password');
  await plain.locator('form[action="/login"] button[type="submit"]').click();
  assert((await plain.locator('[data-recent-status]').innerText()).includes('需要浏览器脚本'), 'no-script explanation');
  assert(await plain.locator('[data-recent-retry]').isHidden(), 'no-script retry is unusable');
  assert(await plain.locator('main a').count() > 0, 'no-script account navigation');
  results.push({width: 390, javascript: false, explanation: true, navigation: true});
  await noScript.close();
  return results;
}
