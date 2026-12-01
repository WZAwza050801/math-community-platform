async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), a = await context.newPage();
    await a.goto('http://127.0.0.1:18974/login?next=%2Fdiscussions%2F102%2Freply');
    await a.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await a.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await a.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await a.waitForURL('**/discussions/102/reply'); await a.waitForLoadState('load');
    const b = await context.newPage();
    await b.goto('http://127.0.0.1:18974/discussions/102/reply'); await b.waitForLoadState('load');
    await a.locator('textarea[name=sourceMarkdown]').fill('甲标签的内容');
    await b.locator('textarea[name=sourceMarkdown]').fill('乙标签的内容');
    const details = b.locator('[data-draft-others]');
    await details.waitFor({state: 'visible'}); await details.locator('summary').click();
    const select = b.locator('[data-draft-other-choice]');
    const option = select.locator('option').filter({hasText: '甲标签的内容'});
    await select.selectOption(await option.first().getAttribute('value'));
    await b.evaluate(() => {
      const set = Storage.prototype.setItem;
      Storage.prototype.setItem = function(key, value) {
        if (String(key).includes(':snapshot:')) throw new Error('quota');
        return set.call(this, key, value);
      };
    });
    b.once('dialog', dialog => dialog.accept());
    await b.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '乙标签的内容' ||
        !(await b.locator('[data-draft-status]').textContent()).includes('无法保留')) throw new Error('quota failure replaced current draft');
    await b.reload(); await b.waitForLoadState('load');
    if (await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '乙标签的内容') throw new Error('quota failure damaged backup');

    await a.getByRole('button', {name: '删除当前本机草稿'}).click();
    await a.reload(); await a.waitForLoadState('load');
    if (await a.locator('textarea[name=sourceMarkdown]').inputValue()) throw new Error('discard restored another tab automatically');
    await b.reload(); await b.waitForLoadState('load');
    if (await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '乙标签的内容') throw new Error('discard removed another tab');
    results.push({width, quotaProtected: true, discardIsolated: true});
    await context.close();
  }
  return results;
}
