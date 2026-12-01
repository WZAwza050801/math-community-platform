async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    await context.addInitScript(() => Object.defineProperty(window, 'sessionStorage', {get() { throw new Error('blocked'); }}));
    const a = await context.newPage();
    await a.goto('http://127.0.0.1:18974/login?next=%2Fdiscussions%2F102%2Freply');
    await a.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await a.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await a.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await a.waitForURL('**/discussions/102/reply'); await a.waitForLoadState('load');
    const b = await context.newPage();
    await b.goto('http://127.0.0.1:18974/discussions/102/reply'); await b.waitForLoadState('load');
    await a.locator('textarea[name=sourceMarkdown]').fill('会话存储受限的甲稿');
    await b.locator('textarea[name=sourceMarkdown]').fill('会话存储受限的乙稿');
    await a.reload(); await a.waitForLoadState('load');
    if (!(await a.locator('[data-draft-status]').textContent()).includes('无法区分标签页')) throw new Error('storage warning missing');
    const details = a.locator('[data-draft-others]');
    await details.waitFor({state: 'visible'}); await details.locator('summary').click();
    const select = a.locator('[data-draft-other-choice]');
    const current = await a.locator('textarea[name=sourceMarkdown]').inputValue();
    const target = current === '会话存储受限的甲稿' ? '会话存储受限的乙稿' : '会话存储受限的甲稿';
    const option = select.locator('option').filter({hasText: target});
    if (!await option.count()) throw new Error('backup unavailable without session storage: ' + JSON.stringify({
      current: await a.locator('textarea[name=sourceMarkdown]').inputValue(), options: await select.locator('option').allTextContents()
    }));
    await select.selectOption(await option.first().getAttribute('value'));
    a.once('dialog', dialog => dialog.accept());
    await a.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await a.locator('textarea[name=sourceMarkdown]').inputValue() !== target ||
        !(await a.locator('[data-draft-status]').textContent()).includes('无法区分标签页')) throw new Error('manual recovery failed');
    results.push({width, warning: true, manualRecovery: true});
    await context.close();
  }
  return results;
}
