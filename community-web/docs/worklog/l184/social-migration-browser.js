async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const p = await context.newPage();
    const home = await p.goto('http://127.0.0.1:18993/');
    if (home.status() !== 200 || !(await p.locator('main').textContent()).includes('数学新闻')) throw new Error('home after upgrade');
    const discussion = await p.goto('http://127.0.0.1:18993/discussions/102?postNumber=70#post-70');
    if (discussion.status() !== 200 || await p.locator('#post-70').count() !== 1) throw new Error('floor after upgrade');
    if (await p.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw new Error('horizontal overflow');
    results.push({ width, javascript: false, home: home.status(), discussion: discussion.status(), floor: 70 });
    await context.close();
  }
  return results;
}
