async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const current = await context.newPage();
    await current.goto('http://127.0.0.1:18987/communities');
    assert(await current.locator('[data-community="staff-room"]').count() === 0, 'private community');
    assert(await current.locator('[data-community="empty-seminar"]').innerText().then(value => value.includes('公开主题 0')), 'empty topic count');
    assert(await current.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1), 'horizontal overflow');
    const details = current.locator('.group details').first();
    await details.locator('summary').focus();
    await current.keyboard.press('Enter');
    assert(!await details.evaluate(el => el.open), 'collapse');
    await current.keyboard.press('Enter');
    assert(await details.evaluate(el => el.open), 'expand');
    await current.screenshot({ path: `docs/worklog/l184/community-directory-${width}.png` });
    await current.getByRole('textbox', { name: '搜索专题' }).fill('数论');
    await current.getByRole('button', { name: '查找' }).click();
    assert(await current.locator('[data-community="number-theory"]').count() === 1 &&
      await current.locator('[data-community="homotopy"]').count() === 0, 'search filter');
    const count = await current.locator('[data-community="number-theory"]').innerText();
    assert(/公开主题 \d+/.test(count), 'public count');
    await current.getByRole('textbox', { name: '搜索专题' }).fill('没有这个专题');
    await current.getByRole('button', { name: '查找' }).click();
    assert((await current.locator('body').innerText()).includes('没有匹配的专题'), 'empty result');
    await current.getByRole('link', { name: '清除搜索' }).click();
    assert(await current.locator('[data-community="number-theory"]').count() === 1, 'clear search');
    results.push({ width, javascript: false, keyboardCollapse: true, longNameNoOverflow: true });
    await context.close();
  }
  return results;
}
