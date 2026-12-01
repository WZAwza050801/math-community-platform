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
    async function open() {
      const summary = p.locator('summary').filter({hasText: '公式'});
      if (!(await summary.evaluate(el => el.parentElement.open))) await summary.click();
      await p.getByRole('button', {name: '数学键盘', exact: true}).click();
      await p.locator('math-field').waitFor({state: 'visible'});
      await p.waitForFunction(() => window.mathVirtualKeyboard?.visible);
    }
    async function value() { return await p.locator('math-field').evaluate(el => el.value); }
    async function enterX(phase) {
      await p.waitForTimeout(250);
      await p.locator('[data-keycap-value="x"]').first().click();
      try { await p.waitForFunction(() => document.querySelector('math-field')?.value.includes('x'), null, {timeout: 2500}); }
      catch (_) {
        await p.screenshot({path: `docs/worklog/l184/math-scratch-failure-${browser.browserType().name()}-${width}.png`});
        throw new Error('virtual key did not insert x: ' + JSON.stringify({phase, width, value: await value(), body: await input.inputValue(), status: await p.locator('[data-math-keyboard-status]').textContent(), focus: await p.evaluate(() => document.activeElement?.tagName)}));
      }
    }
    await input.fill('甲选区乙');
    await input.evaluate(el => { el.focus(); el.setSelectionRange(1, 3, 'forward'); });
    await open(); await enterX('initial');
    await p.getByRole('button', {name: '整篇预览'}).click();
    await p.locator('[data-preview-output]').waitFor({state: 'visible'});
    if (!await p.locator('[data-math-pending-status]').isVisible() ||
        await p.locator('[data-math-pending-status]').getAttribute('role') !== 'status') throw new Error('uninserted formula not indicated in preview');
    await p.screenshot({path: `docs/worklog/l184/math-scratch-pending-${browser.browserType().name()}-${width}.png`, fullPage: true});
    p.once('dialog', dialog => dialog.dismiss());
    await p.getByRole('button', {name: '发表回复'}).click();
    if (!await input.isVisible() || !await p.locator('math-field').isVisible() || await value() !== 'x') throw new Error('cancel from preview did not return to formula');
    await p.getByRole('button', {name: '整篇预览'}).click();
    await p.locator('[data-preview-output]').waitFor({state: 'visible'});
    await p.getByRole('button', {name: '返回编辑'}).click();
    await open();
    if (await value() !== 'x') throw new Error('preview lost scratch');
    await p.reload(); await p.waitForLoadState('load');
    if (await input.inputValue() !== '甲选区乙' || !await p.locator('[data-math-pending-status]').isVisible()) throw new Error('refresh lost source or scratch indicator');
    p.once('dialog', dialog => dialog.dismiss());
    await p.getByRole('button', {name: '发表回复'}).click();
    if (!await p.getByRole('button', {name: '数学键盘', exact: true}).isVisible()) throw new Error('cancel before loading keyboard did not expose opener');
    await open();
    if (await value() !== 'x') throw new Error('refresh lost formula');
    let submissions = 0;
    p.on('request', request => { if (request.method() === 'POST' && request.url().endsWith('/discussions/102/reply')) submissions++; });
    p.once('dialog', dialog => dialog.dismiss());
    await p.getByRole('button', {name: '发表回复'}).click();
    if (submissions || await input.inputValue() !== '甲选区乙' || await value() !== 'x') throw new Error('cancelled submission lost content');
    await p.getByRole('button', {name: '关闭', exact: true}).click();
    await input.evaluate(el => { el.focus(); el.setSelectionRange(1, 3, 'forward'); });
    await open();
    await p.getByRole('button', {name: '插入行内公式'}).click();
    if (await input.inputValue() !== '甲选区\\(x\\)乙' || await p.locator('[data-math-pending-status]').isVisible()) throw new Error('forward selection or scratch clear');
    await p.getByRole('button', {name: '撤销'}).click();
    if (await input.inputValue() !== '甲选区乙') throw new Error('undo did not restore selected text');
    await p.getByRole('button', {name: '重做'}).click();
    if (await input.inputValue() !== '甲选区\\(x\\)乙') throw new Error('redo did not restore formula');
    await p.getByRole('button', {name: '撤销'}).click();
    await input.evaluate(el => { el.focus(); el.setSelectionRange(1, 3, 'backward'); });
    await open(); await enterX('backward');
    await p.getByRole('button', {name: '插入行内公式'}).click();
    if (await input.inputValue() !== '甲\\(x\\)选区乙') throw new Error('backward selection lost text or insertion point');
    await p.getByRole('button', {name: '撤销'}).click();
    await input.evaluate(el => { el.focus(); el.setSelectionRange(1, 3, 'forward'); });
    await open(); await enterX('display');
    await p.getByRole('button', {name: '插入块级公式'}).click();
    if (await input.inputValue() !== '甲选区$$\nx\n$$乙') throw new Error('display formula or selected text lost');
    await p.getByRole('button', {name: '整篇预览'}).click();
    await p.locator('[data-preview-output] .katex-display').first().waitFor({state: 'visible'});
    await p.getByRole('button', {name: '返回编辑'}).click();
    if (await input.inputValue() !== '甲选区$$\nx\n$$乙') throw new Error('display preview changed source');
    await p.screenshot({path: `docs/worklog/l184/math-scratch-${browser.browserType().name()}-${width}.png`, fullPage: true});
    results.push({width, previewPreserved: true, refreshRestored: true, cancelPreserved: true, forward: true, backward: true, blockFormula: true, undoRedo: true});
    await context.close();
  }
  return {browser: browser.browserType().name(), results};
}
