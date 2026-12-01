async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18966', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), first = await context.newPage();
    await first.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    const login = first.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    await first.waitForURL('**/discussions/102/reply');
    const quote = await context.newPage(), topic = await context.newPage();
    await quote.goto(base + '/discussions/102/reply?postNumber=3');
    await topic.goto(base + '/communities/number-theory/compose');
    const targets = [
      {page: first, text: '普通回复正文', count: 1},
      {page: quote, text: '引用回复正文', count: 2},
      {page: topic, text: '主题正文', count: 3}
    ];
    await topic.locator('input[name=title]').fill('公式草稿主题');
    for (const target of targets) {
      const p = target.page;
      await p.locator('textarea[name=sourceMarkdown]').fill(target.text);
      await p.locator('summary').filter({hasText: '公式'}).click();
      await p.getByRole('button', {name: '数学键盘', exact: true}).click();
      await p.locator('math-field').waitFor({state: 'visible'});
      await p.waitForFunction(() => window.mathVirtualKeyboard?.visible);
      await p.waitForTimeout(250);
      for (let i = 0; i < target.count; i++) await p.locator('[data-keycap-value="x"]').first().click();
      await p.waitForFunction(expected => document.querySelector('math-field')?.value === expected, 'x'.repeat(target.count));
      await p.getByRole('button', {name: '关闭', exact: true}).click();
    }
    for (const target of targets) {
      const p = target.page;
      await p.reload(); await p.waitForLoadState('load');
      if (await p.locator('textarea[name=sourceMarkdown]').inputValue() !== target.text || !await p.locator('[data-math-pending-status]').isVisible()) throw new Error('wrong target restored');
      await p.locator('summary').filter({hasText: '公式'}).click();
      await p.getByRole('button', {name: '数学键盘', exact: true}).click();
      await p.locator('math-field').waitFor({state: 'visible'});
      if (await p.locator('math-field').evaluate(el => el.value) !== 'x'.repeat(target.count)) throw new Error('math scratch crossed target');
    }
    if (await topic.locator('input[name=title]').inputValue() !== '公式草稿主题' ||
        await quote.locator('form[data-editor-draft] input[name=postNumber]').inputValue() !== '3' ||
        !await quote.getByRole('link', {name: '查看原楼'}).count()) throw new Error('topic metadata or quote lost');
    results.push({width, ordinary: true, quote: true, topic: true, targetIsolation: true, titleAndQuotePreserved: true});
    await context.close();
  }
  return {browser: browser.browserType().name(), results};
}
