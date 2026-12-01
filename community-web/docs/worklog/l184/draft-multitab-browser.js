async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), first = await context.newPage();
    await first.goto('http://127.0.0.1:18974/login?next=%2Fdiscussions%2F102%2Freply');
    await first.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await first.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await first.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await first.waitForURL('**/discussions/102/reply');
    await first.waitForLoadState('load');
    const second = await context.newPage();
    await second.goto('http://127.0.0.1:18974/discussions/102/reply');
    await second.waitForLoadState('load');
    await first.locator('textarea[name=sourceMarkdown]').fill('第一标签页独立草稿');
    await second.locator('textarea[name=sourceMarkdown]').fill('第二标签页独立草稿');
    await first.reload();
    await first.waitForLoadState('load');
    if (await first.locator('textarea[name=sourceMarkdown]').inputValue() !== '第一标签页独立草稿') throw new Error('first tab draft overwritten');
    await second.reload();
    await second.waitForLoadState('load');
    if (await second.locator('textarea[name=sourceMarkdown]').inputValue() !== '第二标签页独立草稿') throw new Error('second tab draft overwritten');
    results.push({width, firstRestored: true, secondRestored: true});
    await context.close();
  }
  return results;
}
