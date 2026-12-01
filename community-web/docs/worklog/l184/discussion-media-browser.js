async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const current = await context.newPage();
    await current.goto('http://127.0.0.1:18989/discussions?sort=new&community=number-theory');
    await current.getByRole('checkbox', { name: '只看图片' }).check();
    await current.getByRole('button', { name: '筛选', exact: true }).click();
    const ids = async () => current.locator('.topic-row .title-link').evaluateAll(nodes => nodes.map(node => node.getAttribute('href')));
    const first = await ids();
    assert(first.length === 20 && first[0].includes('/300?') && !first.some(href => /\/(301|302|303)\?/.test(href)), 'public image filter');
    await current.getByRole('link', { name: '卡片', exact: true }).click();
    assert(JSON.stringify(await ids()) === JSON.stringify(first) && current.url().includes('media=1'), 'card preserves set');
    const image = current.locator('.discussion-thumbnail').first();
    await image.scrollIntoViewIfNeeded();
    await current.waitForFunction(() => { const img = document.querySelector('.discussion-thumbnail'); return img && img.naturalWidth > 0; });
    const dimension = await image.evaluate(img => ({ width: img.naturalWidth, height: img.naturalHeight }));
    assert(dimension.width <= 320 && dimension.height <= 180, 'bounded thumbnail');
    const markup = await current.content();
    assert(!/fixture-image-(301|302|303)/.test(markup), 'restricted thumbnail leaked');
    await current.screenshot({ path: `docs/worklog/l184/discussion-media-${width}.png` });
    await current.locator('[data-discussions-next]').click();
    const second = await ids();
    assert(second.length > 0 && second.every(href => !first.includes(href)), 'media pagination');
    await current.getByRole('link', { name: '经典', exact: true }).click();
    assert(JSON.stringify(await ids()) === JSON.stringify(second) && current.url().includes('cursor='), 'view preserves page');
    results.push({ width, javascript: false, first: first.length, second: second.length, thumbnail: dimension });
    await context.close();
  }
  return results;
}
