async page => {
  const browser = page.context().browser(), results = [], base = 'http://127.0.0.1:18966';
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), a = await context.newPage();
    async function login(p, email) {
      await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
      const form = p.locator('form[action="/login"]');
      await form.locator('[name=email]').fill(email);
      await form.locator('[name=password]').fill('fixture-password');
      await form.getByRole('button', {name: '登录'}).click();
      await p.waitForURL('**/discussions/102/reply');
    }
    async function open(p) {
      await p.locator('summary').filter({hasText: '公式'}).click();
      await p.getByRole('button', {name: '数学键盘', exact: true}).click();
      await p.locator('math-field').waitFor({state: 'visible'});
      await p.waitForFunction(() => window.mathVirtualKeyboard?.visible);
      await p.waitForTimeout(250);
    }
    await login(a, 'qiao.bei@outside.example');
    await a.locator('textarea[name=sourceMarkdown]').fill('账号甲的正文');
    await open(a); await a.locator('[data-keycap-value="x"]').first().click();
    await a.waitForFunction(() => document.querySelector('math-field')?.value === 'x');
    const b = await context.newPage();
    await login(b, 'wei.wei@campus.example');
    if (await b.locator('[data-math-pending-status]').isVisible() ||
        await b.locator('input[name=mathScratch]').inputValue()) throw new Error('new account inherited formula');
    a.once('dialog', dialog => dialog.accept());
    const responsePromise = a.waitForResponse(response => response.request().method() === 'POST' && response.url().endsWith('/discussions/102/reply'));
    await a.getByRole('button', {name: '发表回复'}).click();
    const response = await responsePromise; await a.waitForLoadState('load');
    if (response.status() !== 403 || (response.request().postData() || '').includes('mathScratch')) throw new Error('account switch was not rejected safely');
    if (await a.locator('[data-math-pending-status]').isVisible() || await a.locator('input[name=mathScratch]').inputValue()) throw new Error('old formula restored under new account');
    await login(b, 'qiao.bei@outside.example');
    await a.goto(base + '/discussions/102/reply');
    await a.getByRole('button', {name: '恢复待确认的草稿'}).click();
    if (await a.locator('textarea[name=sourceMarkdown]').inputValue() !== '账号甲的正文') throw new Error('old account body lost');
    await open(a);
    if (await a.locator('math-field').evaluate(el => el.value) !== 'x') throw new Error('old account formula lost');
    results.push({width, accountIsolated: true, switchedSubmissionRejected: true, oldDraftRecovered: true});
    await context.close();
  }
  return {browser: browser.browserType().name(), results};
}
