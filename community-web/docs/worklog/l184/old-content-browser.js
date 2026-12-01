async page => {
  const browser = page.context().browser(), name = browser.browserType().name(), results = [];
  const check = (value, message) => { if (!value) throw new Error(message); };
  for (const width of [1100, 390]) for (const javascript of [true, false]) {
    const context = await browser.newContext({viewport: {width, height: 844}, javaScriptEnabled: javascript});
    const p = await context.newPage();
    const response = await p.goto('http://127.0.0.1:18980/discussions/102?postNumber=3#post-3');
    check(response.ok(), 'old post status');
    const post = p.locator('#post-3');
    check((await post.innerText()).includes('$100'), 'historical currency');
    check((await post.innerText()).includes('card_uid'), 'historical inline code');
    check(await post.locator('a[href="/api/v1/attachments/demo-pdf-1/content"]').count() === 1, 'historical attachment');
    check(await post.locator('a[href="/problems/Q-A"]').count() === 1, 'historical problem link');
    if (javascript) {
      await post.locator('.katex').first().waitFor();
      check(await post.locator('.katex').count() === 2, 'valid formulas');
      check((await post.innerText()).includes('公式无法排版'), 'invalid formula feedback');
    } else {
      check(await post.locator('.formula-src').count() === 3, 'source formula fallback');
    }
    const dimensions = await p.evaluate(() => ({scrollWidth: document.documentElement.scrollWidth, width: innerWidth}));
    check(dimensions.scrollWidth <= dimensions.width, 'page overflow');
    await p.screenshot({path: `docs/worklog/l184/old-content-${name}-${width}-${javascript ? 'js' : 'nojs'}.png`});
    results.push({width, javascript, rendered: true, dimensions});
    await context.close();
  }
  return results;
}
