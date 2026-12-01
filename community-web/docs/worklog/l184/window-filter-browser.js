async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const result = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const current = await context.newPage();
    await current.goto('http://127.0.0.1:18984/discussions/102?window=1');
    await current.locator('.discussion-filters [name="author"]').selectOption('op');
    await current.locator('.discussion-filters [name="order"]').selectOption('newest');
    await current.locator('.discussion-filters button').click();
    let ids = await current.locator('.floor').evaluateAll(nodes => nodes.map(node => Number(node.id.slice(5))));
    let authors = await current.locator('.floor-author').allTextContents();
    assert(ids.length === 20 && ids[0] === 999 && authors.every(name => name.includes('楼主')), 'op newest');
    const firstPage = ids;
    await current.getByRole('link', { name: '下一段', exact: true }).first().click();
    ids = await current.locator('.floor').evaluateAll(nodes => nodes.map(node => Number(node.id.slice(5))));
    assert(ids.every(id => !firstPage.includes(id)) && current.url().includes('author=op') && current.url().includes('order=newest'), 'filtered page');
    await current.goto('http://127.0.0.1:18984/discussions/102?window=1&author=lin-an&postNumber=60#post-60');
    assert((await current.locator('body').innerText()).includes('已切换为全部楼层'), 'filter reset message');
    assert(await current.locator('#post-60').count() === 1, 'filter conflict target');
    await current.locator('#post-60').getByRole('link', { name: '只看乔北' }).click();
    authors = await current.locator('.floor-author').allTextContents();
    assert(authors.length === 20 && authors.every(name => name.includes('乔北')), 'author trace');
    assert(current.url().includes('author=qiao-bei'), 'author trace url');
    await current.screenshot({ path: `docs/worklog/l184/window-filter-${width}.png` });
    result.push({ width, javascript: false, opFirst: firstPage[0], filteredNextFirst: ids[0], authorRows: authors.length });
    await context.close();
  }
  return result;
}
