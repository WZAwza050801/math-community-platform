async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}, javaScriptEnabled: false});
    const response = await context.request.get('http://127.0.0.1:18976/api/v1/discussions/102');
    const payload = await response.json();
    const post = payload.posts.filter(item => item.sourceMarkdown.includes('列0LongHeaderABCDEFG')).at(-1);
    if (!post || JSON.stringify(post).includes('TABLE-BROWSER-SECRET')) throw new Error('guest API visibility');
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18976/discussions/102?postNumber=' + post.postNumber);
    const floor = p.locator('#post-' + post.postNumber);
    if (await floor.locator('table').count() !== 1 || (await floor.innerText()).includes('TABLE-BROWSER-SECRET')) throw new Error('guest HTML visibility');
    if (await floor.locator('.formula-src').count() !== 2 || !(await floor.innerText()).includes('x+1') ||
        !(await floor.innerText()).includes('y^2')) throw new Error('raw math fallback');
    const region = floor.locator('.editor-table-scroll').first();
    const size = await region.evaluate(el => ({client: el.clientWidth, scroll: el.scrollWidth}));
    if (width === 390) {
      if (size.scroll <= size.client) throw new Error('wide table failed to scroll');
      await region.focus();
      await p.keyboard.press('ArrowRight');
      await p.waitForTimeout(400);
      if (await region.evaluate(el => el.scrollLeft) <= 0) throw new Error('keyboard scroll failed');
    }
    if (await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error('page overflow');
    await floor.screenshot({path: `docs/worklog/l184/table-nojs-${browser.browserType().name()}-${width}.png`});
    results.push({width, guestLocked: true, table: true, rawMath: true, keyboardScroll: width === 390});
    await context.close();
  }
  return results;
}
