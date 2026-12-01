async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}});
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18974/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    await p.waitForLoadState('load');
    const source = p.locator('textarea[name=sourceMarkdown]');
    await source.fill('第一份回复：已提交但回执丢失');
    await p.route('**/discussions/102/reply', async route => {
      if (route.request().method() !== 'POST') return route.continue();
      const response = await route.fetch({maxRedirects: 0});
      if (response.status() !== 303) throw new Error('fixture post was not accepted');
      await route.fulfill({status: 503, body: 'reply lost'});
    }, {times: 1});
    await Promise.all([p.waitForNavigation(), p.getByRole('button', {name: '发表回复'}).click()]);
    await p.goto('http://127.0.0.1:18974/discussions/102/reply');
    await p.getByRole('button', {name: '恢复待确认的草稿'}).waitFor();
    await source.fill('第二份回复：正在编辑');
    await p.reload();
    if (await source.inputValue() !== '第二份回复：正在编辑') throw new Error('new draft lost');
    if (!await p.getByRole('button', {name: '恢复待确认的草稿'}).isVisible()) throw new Error('unconfirmed original draft lost');
    await p.route('**/discussions/102/reply', async route => {
      if (route.request().method() !== 'POST') return route.continue();
      const response = await route.fetch({maxRedirects: 0});
      if (response.status() !== 303) throw new Error('second post was not accepted');
      await route.fulfill({status: 503, body: 'second response lost'});
    }, {times: 1});
    await Promise.all([p.waitForNavigation(), p.getByRole('button', {name: '发表回复'}).click()]);
    await p.goto('http://127.0.0.1:18974/discussions/102/reply');
    const choices = p.getByLabel('选择待确认的草稿');
    if (await choices.locator('option').count() !== 2) throw new Error('multiple unconfirmed drafts lost');
    await p.screenshot({path: `docs/worklog/l184/uncertain-drafts-${browser.browserType().name()}-${width}.png`, fullPage: true});
    await choices.selectOption('0');
    await p.getByRole('button', {name: '恢复待确认的草稿'}).click();
    if (await source.inputValue() !== '第一份回复：已提交但回执丢失') throw new Error('first draft not recoverable');
    await source.fill('第三份回复：正在编辑');
    await choices.selectOption('1');
    p.once('dialog', dialog => dialog.dismiss());
    await p.getByRole('button', {name: '恢复待确认的草稿'}).click();
    if (await source.inputValue() !== '第三份回复：正在编辑') throw new Error('cancelled restore overwrote working draft');
    p.once('dialog', dialog => dialog.accept());
    await p.getByRole('button', {name: '恢复待确认的草稿'}).click();
    if (await source.inputValue() !== '第二份回复：正在编辑') throw new Error('second draft not recoverable');
    await p.getByRole('button', {name: '移除此待确认草稿'}).click();
    await p.reload();
    if (await source.inputValue() !== '第二份回复：正在编辑' ||
        !await p.getByRole('button', {name: '恢复待确认的草稿'}).isVisible()) throw new Error('forget removed unrelated draft');
    results.push({width, separateDrafts: true, multipleReceipts: true, safeSwitch: true, forgetOne: true});
    await context.close();
  }
  return results;
}

