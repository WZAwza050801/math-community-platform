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
    await b.locator('textarea[name=sourceMarkdown]').fill('乙页正在编辑');
    await a.locator('textarea[name=sourceMarkdown]').fill('甲页旧内容');
    const details = b.locator('[data-draft-others]');
    await details.waitFor({state: 'visible'}); await details.locator('summary').click();
    const select = b.locator('[data-draft-other-choice]');
    await select.selectOption(await select.locator('option').filter({hasText: '甲页旧内容'}).first().getAttribute('value'));
    await a.locator('textarea[name=sourceMarkdown]').fill('甲页新内容');
    await b.waitForTimeout(400);
    await b.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '乙页正在编辑') throw new Error('changed selection replaced current draft');
    await select.selectOption(await select.locator('option').filter({hasText: '甲页新内容'}).first().getAttribute('value'));
    b.once('dialog', d => d.accept());
    await b.getByRole('button', {name: '删除所选本机副本'}).click();
    const remaining = await b.evaluate(() => {
      const form = document.querySelector('form[data-editor-draft]');
      const base = 'community-editor-v1:' + JSON.stringify([['user', form.dataset.draftOwner], form.getAttribute('action'), '']);
      return Object.keys(localStorage).filter(key => (key === base || key.startsWith(base + ':snapshot:')) &&
        localStorage.getItem(key).includes('甲页新内容'));
    });
    if (remaining.length) throw new Error('deleted canonical duplicate remains: ' + remaining);
    await a.addInitScript(() => {
      const pointer = Object.keys(sessionStorage).find(key => key.startsWith('community-editor-v1:') && key.endsWith(':current-tab'));
      if (pointer) localStorage.removeItem(sessionStorage.getItem(pointer));
    });
    await a.reload(); await a.waitForLoadState('load');
    if (!(await a.locator('[data-draft-status]').textContent()).includes('副本不可用')) throw new Error('missing own snapshot not reported: ' + JSON.stringify({status: await a.locator('[data-draft-status]').textContent(), body: await a.locator('textarea[name=sourceMarkdown]').inputValue()}));
    if (await a.locator('textarea[name=sourceMarkdown]').inputValue() === '乙页正在编辑') throw new Error('missing snapshot silently restored other tab');
    await b.reload(); await b.waitForLoadState('load');
    if (await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '乙页正在编辑') throw new Error('explicit deletion changed current draft');
    results.push({width, staleSelectionSafe: true, explicitDeletion: true, missingPointerReported: true});
    await context.close();
  }
  return results;
}
