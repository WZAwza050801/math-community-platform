async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto('http://127.0.0.1:18966/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply'); await p.waitForLoadState('load');
    await p.locator('textarea[name=sourceMarkdown]').fill('损坏副本仍可从其他记录恢复');
    const corruptedKey = await p.evaluate(() => {
      const form = document.querySelector('form[data-editor-draft]');
      const base = 'community-editor-v1:' + JSON.stringify([['user', form.dataset.draftOwner], form.getAttribute('action'), '']);
      const key = sessionStorage.getItem(base + ':current-tab');
      if (!key) throw new Error('missing current pointer');
      return key;
    });
    await p.addInitScript(key => localStorage.setItem(key, '{broken-json'), corruptedKey);
    await p.reload(); await p.waitForLoadState('load');
    if (!(await p.locator('[data-draft-status]').textContent()).includes('副本不可用')) throw new Error('corruption not identified: ' + await p.locator('[data-draft-status]').textContent());
    const details = p.locator('[data-draft-others]');
    await details.waitFor({state: 'visible'}); await details.locator('summary').click();
    const select = p.locator('[data-draft-other-choice]');
    const option = select.locator('option').filter({hasText: '损坏副本仍可从其他记录恢复'});
    if (!await option.count()) throw new Error('valid canonical copy inaccessible');
    await select.selectOption(await option.first().getAttribute('value'));
    const before = await p.evaluate(() => {
      const form = document.querySelector('form[data-editor-draft]');
      const base = 'community-editor-v1:' + JSON.stringify([['user', form.dataset.draftOwner], form.getAttribute('action'), '']);
      return {canonical: localStorage.getItem(base), pointer: sessionStorage.getItem(base + ':current-tab')};
    });
    p.on('dialog', dialog => dialog.accept());
    await p.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await p.locator('textarea[name=sourceMarkdown]').inputValue() !== '损坏副本仍可从其他记录恢复') throw new Error('canonical recovery failed: ' + JSON.stringify({
      body: await p.locator('textarea[name=sourceMarkdown]').inputValue(), status: await p.locator('[data-draft-status]').textContent(),
      choices: await select.locator('option').allTextContents(), before
    }));
    if (await p.evaluate(key => localStorage.getItem(key), corruptedKey) !== '{broken-json') throw new Error('corrupt record overwritten');
    results.push({width, validCopyRecovered: true, corruptBytesPreserved: true});
    await context.close();
  }
  return results;
}
