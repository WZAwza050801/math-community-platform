async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto('http://127.0.0.1:18966/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill('甲选区乙');
    await input.evaluate(el => { el.focus(); el.setSelectionRange(1, 3, 'forward'); });
    async function open() {
      await p.locator('summary').filter({hasText: '公式'}).click();
      await p.getByRole('button', {name: '数学键盘', exact: true}).click();
      await p.locator('math-field').waitFor({state: 'visible'});
      await p.waitForFunction(() => window.mathVirtualKeyboard?.visible);
    }
    await open();
    await p.locator('[data-keycap-value="x"]').first().click();
    await p.getByRole('button', {name: '插入行内公式'}).click();
    const afterInsertion = await input.inputValue();
    await open();
    await p.locator('[data-keycap-value="x"]').first().click();
    const beforeReload = await p.locator('math-field').evaluate(el => el.value);
    await p.reload(); await p.waitForLoadState('load'); await open();
    const afterReload = await p.locator('math-field').evaluate(el => el.value);
    results.push({width, afterInsertion, selectedTextPreserved: afterInsertion.includes('选区'), beforeReload, afterReload});
    await context.close();
  }
  return {browser: browser.browserType().name(), results};
}
