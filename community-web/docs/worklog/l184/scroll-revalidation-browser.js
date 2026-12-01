async page => {
  const base = 'http://127.0.0.1:18999', results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}});
    const reader = await context.newPage();
    await reader.goto(base + '/search?q=' + encodeURIComponent('合成讨论') + '&scope=discussion');
    await reader.locator('[data-list-more]').click();
    await reader.waitForFunction(() => document.querySelectorAll('[data-list-content] li').length === 40);
    const selected = reader.locator('[data-list-content] li a').last();
    const href = await selected.getAttribute('href');
    const topicId = Number(href.match(/\/discussions\/(\d+)/)[1]);
    await selected.click();

    const staffContext = await page.context().browser().newContext({viewport: {width, height: 844}});
    const staff = await staffContext.newPage();
    await staff.goto(base + '/login?next=' + encodeURIComponent('/staff/discussions/' + topicId));
    await staff.locator('[name=email]').fill('s1@campus.example');
    await staff.locator('[name=password]').fill('fixture-password');
    await staff.locator('form[action="/login"] button[type="submit"]').click();
    const form = staff.locator('form').filter({has: staff.getByRole('button', {name: '撤下主题'})});
    await form.locator('textarea[name=reason]').fill('隔离返回定位复核');
    await form.getByRole('button', {name: '撤下主题'}).click();
    await staff.getByRole('link', {name: '返回站务'}).waitFor();

    await reader.goBack();
    await reader.waitForFunction(() => {
      const status = document.querySelector('[data-list-status]');
      return status && /已加载更多|结果已更新|没有更多了|继续加载/.test(status.textContent);
    });
    if (await reader.locator(`[data-list-content] a[href*="/discussions/${topicId}"]`).count()) throw new Error('withdrawn topic returned');
    results.push({width, withdrawnTopic: topicId, returnedVisible: false});
    await context.close();
    await staffContext.close();
  }
  const clipboard = await page.context().browser().newContext({permissions: ['clipboard-read', 'clipboard-write']});
  const p = await clipboard.newPage();
  await p.goto(base + '/discussions/102?postNumber=3');
  await p.locator('#post-3').getByRole('button', {name: '复制楼层链接'}).click();
  const actual = await p.evaluate(() => navigator.clipboard.readText());
  if (actual !== base + '/discussions/102?postNumber=3#post-3') throw new Error('system clipboard mismatch');
  results.push({clipboard: 'real Chromium read/write passed'});
  await clipboard.close();
  return results;
}
