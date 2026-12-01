async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), a = await context.newPage();
    await a.goto('http://127.0.0.1:18972/login?next=%2Fdiscussions%2F102%2Freply');
    await a.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await a.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await a.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await a.waitForURL('**/discussions/102/reply'); await a.waitForLoadState('load');
    const b = await context.newPage();
    await b.goto('http://127.0.0.1:18972/discussions/102/reply'); await b.waitForLoadState('load');
    const textA = '多标签结果未确认 ' + width + ' ' + browser.browserType().name();
    await a.locator('textarea[name=sourceMarkdown]').fill(textA);
    const intent = await a.locator('input[name=intentId]').inputValue();
    await b.locator('textarea[name=sourceMarkdown]').fill('另一标签页正在编辑');
    await a.route('**/discussions/102/reply', async route => {
      if (route.request().method() !== 'POST') return route.continue();
      const response = await route.fetch({maxRedirects: 0});
      if (response.status() !== 303) throw new Error('submission not accepted');
      await route.fulfill({status: 503, body: 'response lost'});
    }, {times: 1});
    await Promise.all([a.waitForNavigation(), a.getByRole('button', {name: '发表回复'}).click()]);
    await b.locator('textarea[name=sourceMarkdown]').fill('另一标签页的新内容');
    await a.goto('http://127.0.0.1:18972/discussions/102/reply'); await a.waitForLoadState('load');
    if (!await a.getByRole('button', {name: '恢复待确认的草稿'}).isVisible()) throw new Error('unconfirmed draft overwritten');
    await b.reload(); await b.waitForLoadState('load');
    if (await b.locator('textarea[name=sourceMarkdown]').inputValue() !== '另一标签页的新内容') throw new Error('other tab overwritten');

    const c = await context.newPage();
    await c.goto('http://127.0.0.1:18972/discussions/102/reply'); await c.waitForLoadState('load');
    const details = c.locator('[data-draft-others]');
    await details.waitFor({state: 'visible'}); await details.locator('summary').click();
    const select = c.locator('[data-draft-other-choice]');
    const option = select.locator('option').filter({hasText: textA});
    if (!await option.count() || !(await option.first().innerText()).includes('提交待确认')) throw new Error('pending copy not offered');
    await select.selectOption(await option.first().getAttribute('value'));
    c.once('dialog', dialog => dialog.accept());
    await c.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await c.locator('textarea[name=sourceMarkdown]').inputValue() !== textA ||
        await c.locator('input[name=intentId]').inputValue() !== intent ||
        !await c.getByRole('button', {name: '恢复待确认的草稿'}).isVisible()) throw new Error('pending copy lost intent');
    async function count() {
      const data = await (await context.request.get('http://127.0.0.1:18972/api/v1/discussions/102')).json();
      return data.posts.filter(post => post.sourceMarkdown.includes(textA)).length;
    }
    const before = await count();
    if (before !== 1) throw new Error('unexpected initial count');
    await c.getByRole('button', {name: '发表回复'}).click();
    if (await count() !== before) throw new Error('idempotent retry duplicated reply');
    results.push({width, pendingProtected: true, otherTabProtected: true, recoveredIntent: true, idempotentRetry: true});
    await context.close();
  }
  return results;
}
