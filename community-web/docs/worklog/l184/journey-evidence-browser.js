async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18923';
  const ids = {chromium: {1100: 129, 390: 130}, firefox: {1100: 131, 390: 132}};
  const results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    const topic = ids[browser.browserType().name()][width];
    await p.goto(base + '/login?next=' + encodeURIComponent(`/discussions/${topic}?postNumber=2`));
    await p.locator('[name=email]').fill('qiao.bei@outside.example');
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(`${base}/discussions/${topic}?postNumber=2`), p.locator('form[action="/login"] button').click()]);
    const floor = p.locator('#post-2');
    await floor.locator('.katex').first().waitFor();
    await floor.locator(`a[href="/discussions/${topic}?postNumber=1#post-1"]`).waitFor();
    await floor.scrollIntoViewIfNeeded();
    await p.screenshot({path: `docs/worklog/l184/journey-floor-${browser.browserType().name()}-${width}.png`});
    results.push({width, topic, screenshot: 'quoted published floor'});
    await context.close();
  }
  return results;
}
