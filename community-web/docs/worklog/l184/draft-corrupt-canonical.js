async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), original = await context.newPage();
    await original.goto('http://127.0.0.1:18974/login?next=%2Fdiscussions%2F102%2Freply');
    await original.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await original.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await original.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await original.waitForURL('**/discussions/102/reply'); await original.waitForLoadState('load');
    await original.locator('textarea[name=sourceMarkdown]').fill('旧主记录损坏但副本仍有效');
    const base = await original.evaluate(() => {
      const form = document.querySelector('form[data-editor-draft]');
      return 'community-editor-v1:' + JSON.stringify([['user', form.dataset.draftOwner], form.getAttribute('action'), '']);
    });
    const fresh = await context.newPage();
    await fresh.addInitScript(key => localStorage.setItem(key, '{broken-canonical'), base);
    await fresh.goto('http://127.0.0.1:18974/discussions/102/reply'); await fresh.waitForLoadState('load');
    if (!(await fresh.locator('[data-draft-status]').textContent()).includes('副本不可用')) throw new Error('bad canonical not reported');
    const details = fresh.locator('[data-draft-others]');
    await details.waitFor({state: 'visible'}); await details.locator('summary').click();
    const select = fresh.locator('[data-draft-other-choice]');
    const option = select.locator('option').filter({hasText: '旧主记录损坏但副本仍有效'});
    if (!await option.count()) throw new Error('valid snapshot inaccessible');
    await select.selectOption(await option.first().getAttribute('value'));
    fresh.on('dialog', dialog => dialog.accept());
    await fresh.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await fresh.locator('textarea[name=sourceMarkdown]').inputValue() !== '旧主记录损坏但副本仍有效') throw new Error('snapshot recovery failed');
    if (await fresh.evaluate(key => localStorage.getItem(key), base) !== '{broken-canonical') throw new Error('corrupt canonical overwritten');
    await fresh.reload(); await fresh.waitForLoadState('load');
    if (await fresh.locator('textarea[name=sourceMarkdown]').inputValue() !== '旧主记录损坏但副本仍有效') throw new Error('recovered snapshot lost on refresh');
    results.push({width, validCopyRecovered: true, corruptBytesPreserved: true, refresh: true});
    await context.close();
  }
  return results;
}
