async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const current = await context.newPage();
    await current.goto('http://127.0.0.1:18986/discussions');
    await current.getByRole('combobox', { name: '专题', exact: true }).selectOption('number-theory');
    await current.getByRole('button', { name: '筛选' }).click();
    const first = await current.locator('.topic-row .title-link').allTextContents();
    assert(first.length === 20 && first[0] === '合成讨论 300', 'new order');
    await current.locator('[data-discussions-next]').click();
    const second = await current.locator('.topic-row .title-link').allTextContents();
    assert(second.includes('合成讨论 320') && second.every(title => !first.includes(title)), 'next page');
    assert(current.url().includes('community=number-theory') && current.url().includes('sort=new'), 'cursor filters');
    await current.getByRole('link', { name: '最近活动' }).click();
    assert(current.url().includes('sort=activity') && current.url().includes('community=number-theory') && !current.url().includes('cursor='), 'sort resets cursor');
    const activity = await current.locator('.topic-row .title-link').allTextContents();
    assert(activity.some(title => title === '合成讨论 324') && activity[0] !== first[0], 'activity order');
    await current.screenshot({ path: `docs/worklog/l184/discussion-list-${width}.png` });
    await current.locator('.topic-row .title-link').first().click();
    assert(current.url().includes('window=1') && await current.locator('.floor').count() <= 20, 'open windowed discussion');
    const expired = await current.goto('http://127.0.0.1:18986/discussions?sort=new&community=number-theory&cursor=invalid');
    assert(expired.status() === 409, 'invalid cursor status');
    await current.getByRole('link', { name: '刷新列表' }).click();
    assert(current.url().includes('community=number-theory') && !current.url().includes('cursor='), 'recover expired cursor');
    results.push({ width, javascript: false, first: first.length, second: second.length, activityFirst: activity[0] });
    await context.close();
  }
  return results;
}
