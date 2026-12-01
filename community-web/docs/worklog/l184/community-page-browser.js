async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const current = await context.newPage();
    await current.goto('http://127.0.0.1:18988/communities/number-theory');
    await current.getByRole('link', { name: '最新', exact: true }).click();
    await current.getByRole('combobox', { name: '主题类型' }).selectOption('proof_attempt');
    await current.getByRole('button', { name: '筛选', exact: true }).click();
    const first = await current.locator('[data-topic-id]').evaluateAll(nodes => nodes.map(node => Number(node.dataset.topicId)));
    assert(first.length === 21 && first[0] === 300 && !first.includes(301), 'pinned and filter');
    assert(new Set(first).size === first.length, 'pinned duplicate');
    await current.screenshot({ path: `docs/worklog/l184/community-page-${width}.png` });
    await current.locator('[data-community-next]').click();
    const second = await current.locator('[data-topic-id]').evaluateAll(nodes => nodes.map(node => Number(node.dataset.topicId)));
    assert(second.includes(342) && !second.includes(300) && second.every(id => !first.includes(id)), 'filtered pagination');
    assert(current.url().includes('kind=proof_attempt') && current.url().includes('sort=new'), 'filter retained');
    await current.getByRole('link', { name: '最近活动' }).click();
    assert(current.url().includes('kind=proof_attempt') && !current.url().includes('cursor='), 'sort resets cursor');
    await current.getByRole('combobox', { name: '主题类型' }).selectOption('new_question');
    await current.getByRole('button', { name: '筛选', exact: true }).click();
    assert((await current.locator('body').innerText()).includes('该类型暂无公开主题'), 'empty type');
    const expired = await current.goto('http://127.0.0.1:18988/communities/number-theory?sort=new&kind=proof_attempt&cursor=invalid');
    assert(expired.status() === 409, 'expired cursor');
    await current.getByRole('link', { name: '刷新列表' }).click();
    assert(current.url().includes('kind=proof_attempt') && !current.url().includes('cursor='), 'refresh same filter');
    await current.locator('[data-topic-id="300"] .title-link').click();
    assert(current.url().includes('window=1') && await current.locator('.floor').count() === 1, 'pinned topic entry');
    results.push({ width, javascript: false, first: first.length, second: second.length, pinned: 300 });
    await context.close();
  }
  return results;
}
