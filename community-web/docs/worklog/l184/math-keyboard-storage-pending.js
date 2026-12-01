async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18966', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill('待确认的旧正文');
    await p.route('**/discussions/102/reply', route => route.request().method() === 'POST'
      ? route.fulfill({status: 503, body: 'isolated failure'}) : route.continue(), {times: 1});
    await p.getByRole('button', {name: '发表回复'}).click();
    await p.goto(base + '/discussions/102/reply');
    const restore = p.getByRole('button', {name: '恢复待确认的草稿'});
    await restore.waitFor({state: 'visible'});
    await input.fill('当前正文');
    await p.locator('summary').filter({hasText: '公式'}).click();
    await p.getByRole('button', {name: '数学键盘', exact: true}).click();
    await p.locator('math-field').waitFor({state: 'visible'});
    await p.waitForFunction(() => window.mathVirtualKeyboard?.visible);
    await p.waitForTimeout(250);
    await p.locator('[data-keycap-value="x"]').first().click();
    await p.waitForFunction(() => document.querySelector('math-field')?.value === 'x');
    await p.getByRole('button', {name: '关闭', exact: true}).click();
    await p.evaluate(() => {
      window.__oldSetItem = Storage.prototype.setItem;
      Storage.prototype.setItem = function(key, value) {
        if (String(key).includes(':snapshot:')) throw new Error('quota');
        return window.__oldSetItem.call(this, key, value);
      };
      document.querySelector('textarea[name=sourceMarkdown]').dispatchEvent(new Event('input', {bubbles: true}));
    });
    await restore.click();
    if (await input.inputValue() !== '当前正文' || await p.locator('input[name=mathScratch]').inputValue() !== 'x' ||
        !(await p.locator('[data-draft-status]').textContent()).includes('本机存储不可用')) throw new Error('pending restore overwrote unsaved data');
    await p.evaluate(() => { Storage.prototype.setItem = window.__oldSetItem; });
    await p.reload(); await p.waitForLoadState('load');
    if (await input.inputValue() !== '当前正文' || await p.locator('input[name=mathScratch]').inputValue() !== 'x' || !await restore.isVisible()) throw new Error('last saved copy or pending receipt lost');
    results.push({width, pendingRetained: true, storageFailureBlocked: true, lastSavedBodyAndFormula: true});
    await context.close();
  }
  return {browser: browser.browserType().name(), results};
}
