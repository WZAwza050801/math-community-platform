async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18996/');
    await p.getByRole('link', { name: '七日热门' }).click();
    if (await p.getByText('三十天样例').count()) throw new Error('month fixture in week');
    await p.getByRole('link', { name: '三十日热门' }).click();
    if (!await p.getByRole('link', { name: '三十天样例' }).count()) throw new Error('month fixture missing');
    await p.getByRole('link', { name: '历史上的今天' }).click();
    if (!await p.getByRole('link', { name: '三十天样例' }).count() || !await p.getByRole('link', { name: '历史日期样例' }).count()) throw new Error('history fixture missing');
    if (!await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)) throw new Error('overflow');
    await p.screenshot({ path: `docs/worklog/l184/hot-periods-${width}.png`, fullPage: true });
    results.push({ width, javascript: false, week: true, month: true, history: true });
    await context.close();
  }
  return results;
}
