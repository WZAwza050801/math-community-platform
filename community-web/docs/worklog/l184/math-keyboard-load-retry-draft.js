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
    await input.fill('键盘加载失败的正文');
    async function open() {
      await p.locator('summary').filter({hasText: '公式'}).click();
      await p.getByRole('button', {name: '数学键盘', exact: true}).click();
    }
    await open();
    await p.locator('math-field').waitFor({state: 'visible'});
    await p.waitForFunction(() => window.mathVirtualKeyboard?.visible);
    await p.waitForTimeout(250);
    await p.locator('[data-keycap-value="x"]').first().click();
    await p.waitForFunction(() => document.querySelector('math-field')?.value === 'x');
    await p.reload(); await p.waitForLoadState('load');
    await p.route('**/vendor/mathlive/mathlive-module.js?*', route => route.abort());
    await open();
    await p.getByText('数学键盘加载失败；仍可直接在正文中输入 LaTeX。').waitFor({state: 'visible'});
    if (await input.inputValue() !== '键盘加载失败的正文' ||
        await p.locator('input[name=mathScratch]').inputValue() !== 'x' ||
        !await p.locator('[data-math-pending-status]').isVisible()) throw new Error('load failure lost saved formula');
    await p.getByRole('button', {name: '关闭', exact: true}).click();
    await p.unroute('**/vendor/mathlive/mathlive-module.js?*');
    await open();
    await p.locator('math-field').waitFor({state: 'visible'});
    if (await p.locator('math-field').evaluate(el => el.value) !== 'x') throw new Error('retry did not recover saved formula');
    results.push({width, failureRetained: true, retryRestored: true});
    await context.close();
  }
  return {browser: browser.browserType().name(), results};
}
