async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}});
    const p = await context.newPage();
    const calls = [];
    p.on('request', request => { if (request.url().includes('/api/v1/user-suggestions?')) calls.push(request.url()); });
    await p.goto('http://127.0.0.1:18996/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    const input = p.locator('textarea[name=sourceMarkdown]');
    await p.waitForFunction(() => document.querySelector('textarea[name=sourceMarkdown]')?.getAttribute('aria-autocomplete') === 'list');
    await input.fill('你好 @林');
    await p.getByRole('option', {name: '林安 @lin-an'}).waitFor({state: 'visible'});
    await input.press('Enter');
    if (await input.inputValue() !== '你好 [@lin-an](/users/lin-an) ') throw new Error('mention insertion');
    await p.getByRole('button', {name: '撤销'}).click();
    if (await input.inputValue() !== '你好 @林') throw new Error('mention undo');
    await input.fill('输入 @林');
    await p.getByRole('option', {name: '林安 @lin-an'}).waitFor({state: 'visible'});
    await input.press('Escape');
    if (await p.locator('[data-mention-panel]').isVisible()) throw new Error('escape');
    await input.fill('@no-such-user-l184');
    await p.getByText('没有匹配的用户。').waitFor({state: 'visible'});
    await p.route('**/api/v1/user-suggestions?*', async route => {
      if (route.request().url().includes('q=lin')) await p.waitForTimeout(900);
      try { await route.continue(); } catch (_) {}
    });
    const oldRequest = p.waitForRequest(request => request.url().includes('user-suggestions?q=lin'));
    await input.fill('@lin');
    await oldRequest;
    await input.fill('@wei');
    await p.getByRole('option').filter({hasText: '@wei-wei'}).waitFor({state: 'visible'});
    await p.waitForTimeout(1000);
    if (!await p.getByRole('option').filter({hasText: '@wei-wei'}).isVisible() || await p.getByRole('option').filter({hasText: '@lin-an'}).count()) throw new Error('stale suggestion');
    await p.unroute('**/api/v1/user-suggestions?*');
    await input.fill('联系 email@lin');
    const beforeCode = calls.length;
    await p.waitForTimeout(400);
    if (calls.length !== beforeCode) throw new Error('email triggered suggestions');
    await input.fill('代码 `@lin');
    await p.waitForTimeout(400);
    if (calls.length !== beforeCode) throw new Error('code triggered suggestions');
    await input.evaluate(el => {
      el.focus();
      el.dispatchEvent(new CompositionEvent('compositionstart', {bubbles: true}));
      el.value = '@林';
      el.setSelectionRange(el.value.length, el.value.length);
      el.dispatchEvent(new InputEvent('input', {bubbles: true, isComposing: true}));
    });
    await p.waitForTimeout(400);
    if (calls.length !== beforeCode) throw new Error('composing requested');
    await input.evaluate(el => el.dispatchEvent(new CompositionEvent('compositionend', {bubbles: true})));
    await p.getByRole('option', {name: '林安 @lin-an'}).waitFor({state: 'visible'});
    await input.press('Enter');
    await p.getByRole('button', {name: '整篇预览'}).click();
    const link = p.locator('[data-preview-output] a[href="/users/lin-an"]');
    await link.waitFor({state: 'visible'});
    results.push({width, candidates: true, keyboard: true, undo: true, escape: true, codeAndEmail: true, simulatedComposition: true, previewLink: true});
    await context.close();
  }
  return results;
}
