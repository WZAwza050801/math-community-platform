async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}});
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18996/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('lin.an@campus.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill('中文推导 \\(x+1\\)');
    await input.evaluate(el => { el.focus(); el.setSelectionRange(0, 2); });
    await p.getByRole('button', {name: '粗体'}).click();
    const text = await input.inputValue();
    if (!text.startsWith('**中文**')) throw new Error('selection formatting');
    await p.getByRole('button', {name: '整篇预览'}).click();
    await p.locator('[data-preview-output]').waitFor({state: 'visible'});
    if (!await p.locator('[data-preview-output] strong').count()) throw new Error('preview formatting');
    await p.getByRole('button', {name: '返回编辑'}).click();
    if (await input.inputValue() !== text) throw new Error('preview lost source');
    await p.reload();
    if (await input.inputValue() !== text) throw new Error('draft not restored');
    if (!await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)) throw new Error('horizontal overflow');
    await p.screenshot({path: `docs/worklog/l184/editor-baseline-${width}.png`, fullPage: true});
    results.push({width, selection: true, fullPreview: true, sourcePreserved: true, draftRestored: true});
    await context.close();
  }
  return results;
}
