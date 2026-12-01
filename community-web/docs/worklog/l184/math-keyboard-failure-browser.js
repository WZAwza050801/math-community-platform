async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto('http://127.0.0.1:18966/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill('提交失败后的正文');
    async function open() {
      await p.locator('summary').filter({hasText: '公式'}).click();
      await p.getByRole('button', {name: '数学键盘', exact: true}).click();
      await p.locator('math-field').waitFor({state: 'visible'});
      await p.waitForFunction(() => window.mathVirtualKeyboard?.visible);
      await p.waitForTimeout(250);
    }
    await open();
    await p.locator('[data-keycap-value="x"]').first().click();
    await p.waitForFunction(() => document.querySelector('math-field')?.value.includes('x'));
    await p.locator('math-field').evaluate(el => {
      el.value = '\\text{LOCALONLYMATH}';
      el.dispatchEvent(new Event('input', {bubbles: true, composed: true}));
    });
    const before = await p.locator('math-field').evaluate(el => el.value);
    if (!before.includes('LOCALONLYMATH')) throw new Error('sentinel missing from math field');
    const submittedFields = await p.evaluate(() => [...new FormData(document.querySelector('form[data-editor-draft]')).entries()]
      .map(([key, value]) => [key, String(value)]));
    if (submittedFields.some(([key, value]) => key === 'mathScratch' || value.includes('LOCALONLYMATH'))) throw new Error('uninserted formula would be submitted to server');
    await p.locator('input[name=writeCsrf]').evaluate(el => { el.value = 'invalid-csrf'; });
    p.once('dialog', dialog => dialog.accept());
    const requestPromise = p.waitForRequest(request => request.method() === 'POST' && request.url().endsWith('/discussions/102/reply'));
    const responsePromise = p.waitForResponse(response => response.request().method() === 'POST' && response.url().endsWith('/discussions/102/reply'));
    await p.getByRole('button', {name: '发表回复'}).click();
    const request = await requestPromise, response = await responsePromise;
    if (response.status() !== 403 || (request.postData() || '').includes('mathScratch') ||
        (request.postData() || '').includes('LOCALONLYMATH')) throw new Error('unexpected failure or scratch submitted');
    await p.waitForLoadState('load');
    if (await input.inputValue() !== '提交失败后的正文' || !await p.locator('[data-math-pending-status]').isVisible()) throw new Error('failure lost body or indicator');
    await open();
    if (await p.locator('math-field').evaluate(el => el.value) !== before) throw new Error('failure lost uninserted formula');
    await p.locator('math-field').click({position: {x: 12, y: 15}});
    await p.keyboard.press('Control+A'); await p.keyboard.press('Backspace');
    await p.waitForFunction(() => document.querySelector('math-field')?.value === '');
    if (await p.locator('[data-math-pending-status]').isVisible() || await p.locator('input[name=mathScratch]').inputValue()) throw new Error('cleared formula still pending');
    await p.locator('input[name=writeCsrf]').evaluate(el => { el.value = 'invalid-csrf-again'; });
    let unexpectedDialogs = 0;
    const onDialog = dialog => { unexpectedDialogs++; void dialog.dismiss(); };
    p.on('dialog', onDialog);
    const clearResponse = p.waitForResponse(response => response.request().method() === 'POST' && response.url().endsWith('/discussions/102/reply'));
    await p.getByRole('button', {name: '发表回复'}).click();
    if ((await clearResponse).status() !== 403 || unexpectedDialogs) throw new Error('cleared formula still blocked submission');
    p.off('dialog', onDialog);
    results.push({width, scratchNotSubmitted: true, confirmation: true, serverFailure: 403, bodyRestored: true, scratchRestored: true, clearAllowsSubmit: true});
    await context.close();
  }
  return {browser: browser.browserType().name(), results};
}
