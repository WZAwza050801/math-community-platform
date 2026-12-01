async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}, permissions: ['clipboard-read', 'clipboard-write']});
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18996/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    const latex = '\\frac{1}{2}';
    await p.locator('textarea[name=sourceMarkdown]').fill('复制公式 \\(' + latex + '\\)');
    await p.getByRole('button', {name: '发表回复'}).click();
    const number = new URL(p.url()).searchParams.get('postNumber');
    const formula = p.locator('#post-' + number + ' .formula-scroll');
    await formula.getByRole('button', {name: '复制 LaTeX'}).click();
    if (await p.evaluate(() => navigator.clipboard.readText()) !== latex) throw new Error('copied latex differs');
    await formula.getByRole('button', {name: '查看源码'}).click();
    if (!await formula.locator('.formula-src').isVisible()) throw new Error('source toggle');
    results.push({width, publishedCopy: true, sourceToggle: true});
    await context.close();
  }
  return results;
}
