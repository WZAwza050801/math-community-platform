async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18996/');
    if (!await p.getByText('公开统计').count() || !(await p.locator('body').innerText()).includes('公开问题：')) throw new Error('stats missing');
    await p.goto('http://127.0.0.1:18996/discussions/102?window=1');
    const ids = await p.locator('[data-hot-reply]').evaluateAll(xs => xs.map(x => x.dataset.hotReply));
    if (ids.slice(0, 2).join(',') !== '100,101' || ids.includes('102') || ids.includes('103')) throw new Error('hot index visibility');
    if (!await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)) throw new Error('overflow');
    await p.screenshot({ path: `docs/worklog/l184/hot-replies-${width}.png`, fullPage: false });
    await p.locator('[data-hot-reply="100"] a').click();
    if (!p.url().includes('?postNumber=100#post-100') || !await p.locator('#post-100').count()) throw new Error('floor link');
    results.push({ width, javascript: false, statsVisible: true, publicOnly: true, floorLink: true });
    await context.close();
  }
  return results;
}
