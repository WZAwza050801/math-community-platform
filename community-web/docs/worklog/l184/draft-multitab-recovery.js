async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), a = await context.newPage();
    await a.goto('http://127.0.0.1:18974/login?next=%2Fdiscussions%2F102%2Freply');
    await a.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await a.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await a.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await a.waitForURL('**/discussions/102/reply');
    await a.waitForLoadState('load');
    const sourceA = a.locator('textarea[name=sourceMarkdown]');
    await sourceA.fill('复制前的第一份草稿');
    const [b] = await Promise.all([context.waitForEvent('page'), a.evaluate(() => { window.open(location.href, '_blank'); })]);
    await b.waitForLoadState('load');
    const sourceB = b.locator('textarea[name=sourceMarkdown]');
    if (await sourceB.inputValue() !== '复制前的第一份草稿') throw new Error('duplicate did not restore source');
    await Promise.all([sourceA.fill('标签甲的独立后续'), sourceB.fill('标签乙的独立后续')]);
    await a.reload(); await a.waitForLoadState('load');
    await b.reload(); await b.waitForLoadState('load');
    if (await sourceA.inputValue() !== '标签甲的独立后续' || await sourceB.inputValue() !== '标签乙的独立后续') throw new Error('duplicate tabs overwrote drafts');

    await a.close();
    const c = await context.newPage();
    await c.goto('http://127.0.0.1:18974/discussions/102/reply');
    await c.waitForLoadState('load');
    const sourceC = c.locator('textarea[name=sourceMarkdown]');
    const details = c.locator('[data-draft-others]');
    await details.waitFor({state: 'visible'});
    await details.locator('summary').click();
    const choices = c.locator('[data-draft-other-choice]');
    const option = choices.locator('option').filter({hasText: '标签甲的独立后续'});
    if (!await option.count()) throw new Error('closed tab copy is not offered');
    await choices.selectOption(await option.first().getAttribute('value'));
    await sourceC.fill('第三标签页正在编辑');
    c.once('dialog', dialog => dialog.dismiss());
    await c.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await sourceC.inputValue() !== '第三标签页正在编辑') throw new Error('cancelled restore overwrote current text');
    c.once('dialog', dialog => dialog.accept());
    await c.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await sourceC.inputValue() !== '标签甲的独立后续') throw new Error('failed to recover closed tab');
    await c.waitForFunction(() => [...document.querySelectorAll('[data-draft-other-choice] option')]
      .some(option => option.textContent.includes('第三标签页正在编辑')), null, {timeout: 2500});
    const previous = choices.locator('option').filter({hasText: '第三标签页正在编辑'});
    await choices.selectOption(await previous.first().getAttribute('value'));
    c.once('dialog', dialog => dialog.accept());
    await c.getByRole('button', {name: '恢复所选本机草稿'}).click();
    if (await sourceC.inputValue() !== '第三标签页正在编辑') throw new Error('replaced working draft was not preserved');
    await c.reload(); await c.waitForLoadState('load');
    if (await sourceC.inputValue() !== '第三标签页正在编辑' || await sourceB.inputValue() !== '标签乙的独立后续') throw new Error('recovered drafts were mixed');
    await c.screenshot({path: `docs/worklog/l184/draft-tabs-${browser.browserType().name()}-${width}.png`, fullPage: true});
    results.push({width, duplicate: true, simultaneousEdits: true, closedTabRecovery: true, cancelSafe: true});
    await context.close();
  }
  return results;
}
