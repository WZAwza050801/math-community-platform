async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    await context.addInitScript(() => Object.defineProperty(window, 'sessionStorage', {get() { throw new Error('blocked'); }}));
    const a = await context.newPage();
    await a.goto('http://127.0.0.1:18971/login?next=%2Fdiscussions%2F102%2Freply');
    await a.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await a.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await a.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await a.waitForURL('**/discussions/102/reply'); await a.waitForLoadState('load');
    const b = await context.newPage();
    await b.goto('http://127.0.0.1:18971/discussions/102/reply'); await b.waitForLoadState('load');
    await a.locator('textarea[name=sourceMarkdown]').fill('会话禁用甲正文');
    await a.route('**/api/v1/me/file-drafts/**', route => route.fulfill({status: 503, body: 'retry'}), {times: 1});
    await a.locator('[data-file-input]').setInputFiles({name: 'alpha-session.tex', mimeType: 'text/plain', buffer: Buffer.from('alpha proof')});
    await a.getByRole('button', {name: '重试', exact: true}).waitFor();
    await b.locator('textarea[name=sourceMarkdown]').fill('会话禁用乙正文');
    await b.locator('[data-file-input]').setInputFiles({name: 'beta-session.tex', mimeType: 'text/plain', buffer: Buffer.from('beta proof')});
    await b.locator('[data-file-list] li').filter({hasText: 'beta-session.tex'}).getByRole('button', {name: '插入正文'}).waitFor();
    await a.reload(); await a.waitForLoadState('load');
    await a.waitForTimeout(300);
    const body = await a.locator('textarea[name=sourceMarkdown]').inputValue();
    const alpha = await a.locator('[data-file-list] li').filter({hasText: 'alpha-session.tex'}).count();
    const beta = await a.locator('[data-file-list] li').filter({hasText: 'beta-session.tex'}).count();
    if ((body === '会话禁用甲正文' && beta) || (body === '会话禁用乙正文' && alpha)) {
      throw new Error('draft body and attachment mixed: ' + JSON.stringify({body, alpha, beta}));
    }
    results.push({width, body, alpha, beta});
    await context.close();
  }
  return results;
}
